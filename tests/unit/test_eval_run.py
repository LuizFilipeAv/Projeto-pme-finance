"""Caching and daily-limit handling for the eval command."""

from pathlib import Path

import pytest

from evals import run
from evals.golden import GoldenItem, load_golden
from evals.llm.base import (
    ChatResponse,
    DailyLimitReachedError,
    Message,
    ToolCall,
    ToolSpec,
    Usage,
)
from evals.run import _resume_paths, _write_traces, run_all


class LimitedProvider:
    name = "ollama"
    model = "qwen3:4b"

    def __init__(self, limit_after: int) -> None:
        self.limit_after = limit_after
        self.calls = 0

    async def chat(
        self, messages: list[Message], tools: list[ToolSpec], *, max_tokens: int
    ) -> ChatResponse:
        self.calls += 1
        if self.calls > self.limit_after:
            raise DailyLimitReachedError()
        return ChatResponse(
            text="```json\n{}\n```",
            stop="end",
            usage=Usage(input_tokens=10, output_tokens=1),
            latency_s=0,
        )


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_daily_limit_leaves_cached_answers_for_resume(
    demo_dir: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(run, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(run, "TRACES_DIR", tmp_path / "traces")
    items: list[GoldenItem] = load_golden()[:2]
    first = LimitedProvider(limit_after=1)
    traces, limited = await run_all(first, ["tools"], items, 1, 1, data_dir=demo_dir)
    assert limited
    assert len(traces) == 1

    out, marker = _resume_paths(False)
    _write_traces(out, traces)
    marker.touch()
    resumed_out, resumed_marker = _resume_paths(True)
    assert (resumed_out, resumed_marker) == (out, marker)

    second = LimitedProvider(limit_after=10)
    completed, limited = await run_all(second, ["tools"], items, 1, 1, data_dir=demo_dir)
    assert not limited
    assert len(completed) == 2
    assert second.calls == 1


class ToolUseProvider:
    """Scripted model: question -> tool call -> (tool result) -> final answer."""

    name = "ollama"
    model = "qwen3:4b"

    def __init__(self) -> None:
        self.requests: list[list[Message]] = []

    async def chat(
        self, messages: list[Message], tools: list[ToolSpec], *, max_tokens: int
    ) -> ChatResponse:
        self.requests.append(list(messages))
        if len(self.requests) == 1:
            return ChatResponse(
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
            )
        return ChatResponse(
            text='Pronto.\n```json\n{"month": "2026-07"}\n```',
            stop="end",
            usage=Usage(input_tokens=1_000, output_tokens=100),
            latency_s=0,
        )


@pytest.mark.anyio
async def test_run_all_runs_a_full_tool_use_loop(
    demo_dir: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(run, "CACHE_DIR", tmp_path / "cache")
    item = next(item for item in load_golden() if item.category == "fator_r")
    provider = ToolUseProvider()
    traces, limited = await run_all(provider, ["tools"], [item], 1, 1, data_dir=demo_dir)
    assert not limited
    (trace,) = traces
    assert [call.name for call in trace.tool_calls] == ["compute_fator_r"]
    assert '"annex_changes"' in trace.tool_calls[0].output
    assert trace.answer_json == {"month": "2026-07"}
    assert trace.error is None
    assert (trace.api_calls, trace.input_tokens, trace.output_tokens) == (2, 2_000, 200)
    assert trace.cost_usd == "0"
    first, second = provider.requests
    assert first[-1].role == "user"
    assert item.question in first[-1].content
    assert [m.role for m in second][-2:] == ["assistant", "tool"]
    assert second[-1].tool_call_id == "tu_1"
    assert len(list((tmp_path / "cache").glob("*.json"))) == 1
