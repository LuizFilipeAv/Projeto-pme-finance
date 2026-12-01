"""The eval tool-use loop against the real MCP server, with a scripted fake model (no API cost)."""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from anthropic.types import Message
from mcp.client import Client

from evals.golden import load_golden
from evals.harness import extract_answer_json, run_with_tools, tool_params, user_prompt
from pme_finance_mcp.server.app import build_server


def message(content: list[dict[str, Any]], stop_reason: str) -> Message:
    return Message.model_validate(
        {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "claude-haiku-5-5",
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {
                "input_tokens": 1_000,
                "output_tokens": 100,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 2_000,
            },
        }
    )


class FakeMessages:
    def __init__(self, script: list[Message]) -> None:
        self.script = script
        self.requests: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Message:
        self.requests.append(kwargs)
        return self.script[len(self.requests) - 1]


class FakeAnthropic:
    def __init__(self, script: list[Message]) -> None:
        self.messages = FakeMessages(script)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def mcp(demo_dir: Path) -> AsyncIterator[Client]:
    async with Client(build_server(demo_dir)) as client:
        yield client


@pytest.mark.anyio
async def test_loop_runs_tools_and_records_usage(mcp: Client) -> None:
    item = next(i for i in load_golden() if i.category == "fator_r")
    answer = '{"month": "2026-07", "tax_difference_brl": -6393.68}'
    final = f'Mudou em julho de 2026.\n```json\n{answer}\n```'
    fake = FakeAnthropic(
        [
            message(
                [
                    {
                        "type": "tool_use",
                        "id": "tu_1",
                        "name": "compute_fator_r",
                        "input": {"reference_month": "2026-12"},
                    }
                ],
                "tool_use",
            ),
            message([{"type": "text", "text": final}], "end_turn"),
        ]
    )
    tools = await tool_params(mcp)
    trace = await run_with_tools(
        fake,  # type: ignore[arg-type]
        mcp,
        tools,
        item,
        model="claude-haiku-5-5",
        repeat=0,
    )
    assert [call.name for call in trace.tool_calls] == ["compute_fator_r"]
    assert '"annex_changes"' in trace.tool_calls[0].output
    assert trace.answer_json == {"month": "2026-07", "tax_difference_brl": -6393.68}
    assert (trace.api_calls, trace.input_tokens, trace.cache_read_input_tokens) == (2, 2_000, 4_000)
    # haiku: 2,000 x $0.10 + 200 x $0.50 + 4,000 x $0.01 per million = $0.00034
    assert trace.cost_usd == "0.000340"
    second = fake.messages.requests[1]["messages"]
    assert second[-1]["content"][0]["tool_use_id"] == "tu_1"
    assert "Keys for the final JSON block" in user_prompt(item)


def test_extract_answer_json_takes_the_last_valid_block() -> None:
    text = 'a\n```json\n{"x": 1}\n```\nb\n```json\n{"x": 2}\n```'
    assert extract_answer_json(text) == {"x": 2}
    assert extract_answer_json("no block") is None
    assert extract_answer_json("```json\n{oops}\n```") is None
