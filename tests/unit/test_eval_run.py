"""Caching and daily-limit handling for the eval command."""

from pathlib import Path

import pytest

from evals import run
from evals.golden import GoldenItem, load_golden
from evals.llm.base import ChatResponse, DailyLimitReachedError, Message, ToolSpec, Usage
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
