"""Run one golden question against a model, with MCP tools or with raw data (baseline).

The tool-use loop is written directly against the Anthropic SDK (see ADR 0004): every message
that enters the context is built here, and every API call's usage is recorded.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Literal

import anthropic
from anthropic.types import MessageParam, ToolParam, ToolResultBlockParam
from mcp.client import Client
from pydantic import BaseModel, Field

from evals.golden import GoldenItem
from evals.pricing import Usage, cost_usd
from pme_finance_mcp.data.schema import TABLES
from pme_finance_mcp.server.app import INSTRUCTIONS

Mode = Literal["tools", "baseline"]

MAX_TURNS = 12
MAX_TOKENS = 16_000
HARNESS_VERSION = "1"

ANSWER_RULES = """\
Answer in Brazilian Portuguese, concisely, for a small-business owner. At the very end add a fenced
```json block with exactly the keys requested below and nothing else. Number formats inside the
JSON: money in reais as a plain number with a dot decimal separator (e.g. -6393.68), percentages
in percent units (e.g. 29.11 for 29,11%), months as "YYYY-MM", ids and names as strings. If the
data does not contain the answer, say so and return an empty JSON object {}.
"""

TOOLS_SYSTEM = INSTRUCTIONS + "\n" + ANSWER_RULES

BASELINE_SYSTEM = """\
You are a financial analyst for a small Brazilian digital agency (fictitious, synthetic data)
taxed under Simples Nacional. The company's raw data is below as CSV tables (money in integer
cents), followed by the Simples Nacional tables and the definitions used by the company.
Answer the user's question from this data. Months are YYYY-MM and ranges are inclusive.
"""


class ToolCall(BaseModel):
    name: str
    arguments: dict[str, Any]
    output: str
    is_error: bool


class Trace(BaseModel):
    """Everything about one answered question: the unit the checks and the report consume."""

    question_id: str
    model: str
    mode: Mode
    repeat: int
    final_text: str = ""
    answer_json: dict[str, Any] | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    api_calls: int = 0
    stop_reason: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cost_usd: str = "0"
    latency_s: float = 0.0
    error: str | None = None
    cached: bool = False


def user_prompt(item: GoldenItem) -> str:
    if item.values:
        keys = "\n".join(f'- "{key}": {value.hint}' for key, value in item.values.items())
        tail = f"Keys for the final JSON block:\n{keys}"
    else:
        tail = "Final JSON block: the keys you can support with data, or {} if none."
    return f"{item.question}\n\n{tail}"


_JSON_BLOCK = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)


def extract_answer_json(text: str) -> dict[str, Any] | None:
    """The last fenced JSON object in the answer, or None if absent or invalid."""
    blocks = _JSON_BLOCK.findall(text)
    if not blocks:
        return None
    try:
        parsed = json.loads(blocks[-1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def baseline_context(data_dir: Path) -> str:
    """All tables as CSV plus the tax tables and the data dictionary: the no-tools context."""
    parts = [BASELINE_SYSTEM]
    for table in (*TABLES,):
        parts.append(f"\n## {table}.csv\n{(data_dir / f'{table}.csv').read_text('utf-8')}")
    metadata = json.loads((data_dir / "metadata.json").read_text("utf-8"))
    parts.append(f"\n## metadata.json\n{json.dumps(metadata, ensure_ascii=False)}")
    tables = Path(__file__).parents[1] / "src/pme_finance_mcp/tax/tables_2026.json"
    parts.append(f"\n## Simples Nacional tables\n{tables.read_text('utf-8')}")
    definitions = Path(__file__).parents[1] / "docs/data-model.md"
    parts.append(f"\n## Definitions\n{definitions.read_text('utf-8')}")
    parts.append("\n" + ANSWER_RULES)
    return "\n".join(parts)


def cache_key(item: GoldenItem, model: str, mode: Mode, repeat: int, version: str) -> str:
    payload = json.dumps(
        [HARNESS_VERSION, item.model_dump(mode="json"), model, mode, repeat, version],
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:24]


def _usage(response: anthropic.types.Message) -> Usage:
    u = response.usage
    return Usage(
        input_tokens=u.input_tokens,
        output_tokens=u.output_tokens,
        cache_creation_input_tokens=u.cache_creation_input_tokens or 0,
        cache_read_input_tokens=u.cache_read_input_tokens or 0,
    )


def _text(response: anthropic.types.Message) -> str:
    return "".join(block.text for block in response.content if block.type == "text")


def _finish(trace: Trace, usage: Usage, started: float, final: str) -> Trace:
    return trace.model_copy(
        update={
            "final_text": final,
            "answer_json": extract_answer_json(final),
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cache_creation_input_tokens": usage.cache_creation_input_tokens,
            "cache_read_input_tokens": usage.cache_read_input_tokens,
            "cost_usd": str(cost_usd(trace.model, usage)),
            "latency_s": round(time.perf_counter() - started, 3),
        }
    )


async def tool_params(client: Client) -> list[ToolParam]:
    tools = (await client.list_tools()).tools
    params: list[ToolParam] = [
        {"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
        for t in tools
    ]
    params[-1]["cache_control"] = {"type": "ephemeral"}
    return params


async def run_with_tools(
    api: anthropic.AsyncAnthropic,
    mcp: Client,
    tools: list[ToolParam],
    item: GoldenItem,
    *,
    model: str,
    repeat: int,
) -> Trace:
    trace = Trace(question_id=item.id, model=model, mode="tools", repeat=repeat)
    messages: list[MessageParam] = [{"role": "user", "content": user_prompt(item)}]
    usage = Usage()
    started = time.perf_counter()
    calls: list[ToolCall] = []
    response = None
    for _ in range(MAX_TURNS):
        response = await api.messages.create(
            model=model,
            max_tokens=MAX_TOKENS,
            system=[{"type": "text", "text": TOOLS_SYSTEM, "cache_control": {"type": "ephemeral"}}],
            tools=tools,
            messages=messages,
        )
        usage += _usage(response)
        trace.api_calls += 1
        if response.stop_reason != "tool_use":
            break
        messages.append({"role": "assistant", "content": response.content})
        results: list[ToolResultBlockParam] = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            arguments = dict(block.input) if isinstance(block.input, dict) else {}
            result = await mcp.call_tool(block.name, arguments)
            if result.structured_content is not None:
                output = json.dumps(result.structured_content, ensure_ascii=False)
            else:
                output = " ".join(getattr(c, "text", "") for c in result.content)
            calls.append(
                ToolCall(
                    name=block.name, arguments=arguments, output=output, is_error=result.is_error
                )
            )
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                    "is_error": result.is_error,
                }
            )
        messages.append({"role": "user", "content": results})
    trace.tool_calls = calls
    trace.stop_reason = response.stop_reason if response else None
    if response is not None and response.stop_reason == "tool_use":
        trace.error = f"stopped after {MAX_TURNS} turns"
    return _finish(trace, usage, started, _text(response) if response else "")


async def run_baseline(
    api: anthropic.AsyncAnthropic, context: str, item: GoldenItem, model: str, repeat: int
) -> Trace:
    trace = Trace(question_id=item.id, model=model, mode="baseline", repeat=repeat)
    started = time.perf_counter()
    async with api.messages.stream(
        model=model,
        max_tokens=MAX_TOKENS,
        system=[{"type": "text", "text": context, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user_prompt(item)}],
    ) as stream:
        response = await stream.get_final_message()
    trace.api_calls = 1
    trace.stop_reason = response.stop_reason
    return _finish(trace, _usage(response), started, _text(response))
