"""The provider-neutral eval tool loop against the real MCP server."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from mcp.client import Client

from evals.golden import load_golden
from evals.harness import (
    baseline_context,
    extract_answer_json,
    run_with_tools,
    tool_specs,
    user_prompt,
)
from evals.llm import load_config
from evals.llm.base import ChatResponse, Message, ToolCall, ToolSpec, Usage
from pme_finance_mcp.server.app import build_server


class FakeProvider:
    name = "ollama"
    model = "qwen3:4b"

    def __init__(self, script: list[ChatResponse]) -> None:
        self.script = script
        self.requests: list[list[Message]] = []

    async def chat(
        self, messages: list[Message], tools: list[ToolSpec], *, max_tokens: int
    ) -> ChatResponse:
        self.requests.append(messages)
        return self.script[len(self.requests) - 1]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def mcp(demo_dir: Path) -> AsyncIterator[Client]:
    async with Client(build_server(demo_dir)) as client:
        yield client


@pytest.mark.anyio
async def test_loop_runs_tools_and_records_usage(mcp: Client) -> None:
    item = next(item for item in load_golden() if item.category == "fator_r")
    answer = '{"month": "2026-07", "tax_difference_brl": -6393.68}'
    final = f"Mudou em julho de 2026.\n```json\n{answer}\n```"
    fake = FakeProvider(
        [
            ChatResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="tu_1",
                        name="compute_fator_r",
                        arguments={"reference_month": "2026-12"},
                    )
                ],
                stop="tool_calls",
                usage=Usage(input_tokens=1_000, output_tokens=100),
                latency_s=0,
            ),
            ChatResponse(
                text=final,
                stop="end",
                usage=Usage(input_tokens=1_000, output_tokens=100),
                latency_s=0,
            ),
        ]
    )
    trace = await run_with_tools(fake, mcp, await tool_specs(mcp), item, repeat=0)
    assert [call.name for call in trace.tool_calls] == ["compute_fator_r"]
    assert '"annex_changes"' in trace.tool_calls[0].output
    assert trace.answer_json == {"month": "2026-07", "tax_difference_brl": -6393.68}
    assert (trace.api_calls, trace.input_tokens, trace.output_tokens) == (2, 2_000, 200)
    assert trace.cost_usd == "0"
    assert trace.estimated_cost_usd == "0.000300"
    result = fake.requests[1][-1]
    assert (result.role, result.tool_call_id, result.name) == ("tool", "tu_1", "compute_fator_r")
    assert "Keys for the final JSON block" in user_prompt(item)


def test_extract_answer_json_takes_the_last_valid_block() -> None:
    text = 'a\n```json\n{"x": 1}\n```\nb\n```json\n{"x": 2}\n```'
    assert extract_answer_json(text) == {"x": 2}
    assert extract_answer_json("no block") is None
    assert extract_answer_json("```json\n{oops}\n```") is None


def test_baseline_context_is_budgeted_and_has_fator_r_inputs(demo_dir: Path) -> None:
    item = next(item for item in load_golden() if item.category == "fator_r")
    context, truncated = baseline_context(demo_dir, item, 8_000)
    assert len(context) <= 32_000
    assert not truncated
    assert "## prior history" in context
    assert "## tax tables" in context
    assert "## overdue invoices" not in context

    tiny, was_truncated = baseline_context(demo_dir, item, 20)
    assert was_truncated
    assert len(tiny) < len(context)


def test_baseline_context_is_full_for_gemini(demo_dir: Path) -> None:
    item = load_golden()[0]
    context, truncated = baseline_context(demo_dir, item, None)
    assert not truncated
    assert "## invoices.csv" in context
    assert "## definitions" in context


def test_configured_budgets_ollama_aggregated_gemini_full(demo_dir: Path) -> None:
    config = load_config()
    assert config.ollama.baseline_context_tokens == 8_000
    assert config.gemini.baseline_context_tokens is None
    full_invoices = (demo_dir / "invoices.csv").read_text("utf-8")
    for item in load_golden():
        local, truncated = baseline_context(demo_dir, item, config.ollama.baseline_context_tokens)
        assert len(local) <= 8_000 * 4, item.id  # ~4 characters per token
        assert truncated == (item.category == "clients" or item.id == "q040"), item.id
        assert full_invoices not in local  # aggregated by month, not the raw table
        free, free_truncated = baseline_context(
            demo_dir, item, config.gemini.baseline_context_tokens
        )
        assert not free_truncated
        assert full_invoices in free  # the complete CSV
