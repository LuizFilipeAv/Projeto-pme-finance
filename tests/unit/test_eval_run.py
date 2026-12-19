"""Caching and daily-limit handling for the eval command."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from evals import run
from evals.golden import GoldenItem, load_golden
from evals.harness import Trace
from evals.llm.base import (
    ChatResponse,
    DailyLimitReachedError,
    Message,
    ProviderUnavailableError,
    ToolCall,
    ToolSpec,
    Usage,
)
from evals.llm.ratelimit import RateLimiter
from evals.report import ReportError
from evals.run import _resume_paths, _write_traces, app, check_thresholds, run_all


class LimitedProvider:
    name = "ollama"
    model = "qwen3:4b"

    def __init__(self, limit_after: int) -> None:
        self.limit_after = limit_after
        self.calls = 0

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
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
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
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


NOON = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


class MeteredProvider:
    """Fake provider with a daily request limit; every accepted call is counted."""

    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def __init__(self, state: Path, rpd: int | None) -> None:
        self.calls = 0
        self.unavailable = False
        self.set_limit(state, rpd)

    def set_limit(self, state: Path, rpd: int | None) -> None:
        self.limiter = RateLimiter(None, rpd, state, clock=lambda: NOON)

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> ChatResponse:
        if self.unavailable:
            raise ProviderUnavailableError("Ollama is not running; start it with `ollama serve`.")
        await self.limiter.acquire()
        self.calls += 1
        return ChatResponse(
            text=f'ok\n```json\n{{"n": {len(messages)}}}\n```',
            stop="end",
            usage=Usage(input_tokens=10, output_tokens=1),
            latency_s=0,
        )


@pytest.fixture
def cli(demo_dir: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(run, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(run, "TRACES_DIR", tmp_path / "traces")
    monkeypatch.setattr(run, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.setattr(run, "ensure_demo_data", lambda _path: demo_dir)
    return tmp_path


def _use(monkeypatch: pytest.MonkeyPatch, provider: MeteredProvider) -> None:
    monkeypatch.setattr(run, "get_provider", lambda name, model=None: provider)


def _final_traces(directory: Path) -> list[Trace]:
    (path,) = sorted(
        path for path in directory.glob("*.jsonl") if not path.name.endswith(".scored.jsonl")
    )
    return [Trace.model_validate_json(line) for line in path.read_text("utf-8").splitlines()]


def _comparable(traces: list[Trace]) -> list[dict[str, object]]:
    return [trace.model_dump(exclude={"cached", "latency_s"}) for trace in traces]


@pytest.mark.anyio
async def test_second_run_makes_no_calls(demo_dir: Path, cli: Path) -> None:
    items = load_golden()[:2]
    provider = MeteredProvider(cli / "limit.json", None)
    first, _ = await run_all(provider, ["tools"], items, 1, 1, data_dir=demo_dir)
    assert provider.calls == 2
    second, _ = await run_all(provider, ["tools"], items, 1, 1, data_dir=demo_dir)
    assert provider.calls == 2
    assert all(trace.cached for trace in second)
    assert _comparable(first) == _comparable(second)


@pytest.mark.anyio
async def test_cache_key_separates_provider_model_mode_and_repeat(
    demo_dir: Path, cli: Path
) -> None:
    item = load_golden()[0]
    provider = MeteredProvider(cli / "limit.json", None)
    await run_all(provider, ["tools"], [item], 1, 1, data_dir=demo_dir)
    provider.model = "another-model"
    await run_all(provider, ["tools"], [item], 1, 1, data_dir=demo_dir)
    await run_all(provider, ["tools"], [item], 2, 1, data_dir=demo_dir)  # repeat 1 is new
    assert provider.calls == 3


@pytest.mark.anyio
async def test_repeat_and_mode_both_give_distinct_traces(demo_dir: Path, cli: Path) -> None:
    item = load_golden()[0]
    provider = MeteredProvider(cli / "limit.json", None)
    traces, limited = await run_all(
        provider, ["tools", "baseline"], [item], 3, 1, data_dir=demo_dir
    )
    assert not limited
    assert sorted((t.mode, t.repeat) for t in traces) == [
        ("baseline", 0),
        ("baseline", 1),
        ("baseline", 2),
        ("tools", 0),
        ("tools", 1),
        ("tools", 2),
    ]
    assert provider.calls == 6


def test_daily_limit_exits_3_saves_partial_and_resume_finishes(
    cli: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = CliRunner()
    state = cli / "limit.json"
    provider = MeteredProvider(state, rpd=3)
    _use(monkeypatch, provider)

    stopped = runner.invoke(app, ["--provider", "gemini", "--subset", "smoke"])
    assert stopped.exit_code == 3
    assert "run again tomorrow with --resume" in stopped.output
    assert len(_final_traces(cli / "traces")) == 3
    assert len(list((cli / "traces").glob("*.partial"))) == 1
    assert provider.calls == 3

    provider.set_limit(cli / "next-day.json", rpd=100)  # a new day
    resumed = runner.invoke(app, ["--provider", "gemini", "--subset", "smoke", "--resume"])
    assert resumed.exit_code == 0, resumed.output
    assert provider.calls == 8  # 3 + 5: no call was repeated
    assert not list((cli / "traces").glob("*.partial"))
    interrupted = _final_traces(cli / "traces")
    assert len(interrupted) == 8

    # The same set as one uninterrupted run with an empty cache.
    clean_dir = cli / "clean"
    monkeypatch.setattr(run, "CACHE_DIR", clean_dir / "cache")
    monkeypatch.setattr(run, "TRACES_DIR", clean_dir / "traces")
    fresh = MeteredProvider(clean_dir / "limit.json", rpd=None)
    _use(monkeypatch, fresh)
    assert runner.invoke(app, ["--provider", "gemini", "--subset", "smoke"]).exit_code == 0
    assert fresh.calls == 8
    assert _comparable(interrupted) == _comparable(_final_traces(clean_dir / "traces"))


def test_resume_without_a_partial_run_is_a_clear_error(
    cli: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = MeteredProvider(cli / "limit.json", None)
    _use(monkeypatch, provider)
    result = CliRunner().invoke(app, ["--provider", "gemini", "--resume"])
    assert result.exit_code == 1
    assert "No partial run to resume" in result.output
    assert provider.calls == 0


def test_unavailable_provider_exits_2_with_a_short_message(
    cli: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = MeteredProvider(cli / "limit.json", None)
    provider.unavailable = True
    _use(monkeypatch, provider)
    result = CliRunner().invoke(app, ["--provider", "gemini", "--subset", "smoke"])
    assert result.exit_code == 2
    assert "Provider unavailable: Ollama is not running" in result.output
    assert "Traceback" not in result.output
    assert isinstance(result.exception, SystemExit)


def test_full_run_writes_report_and_scored_traces(
    cli: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = MeteredProvider(cli / "limit.json", None)
    _use(monkeypatch, provider)
    result = CliRunner().invoke(app, ["--provider", "gemini", "--subset", "smoke"])
    assert result.exit_code == 0, result.output
    (scored,) = (cli / "traces").glob("*.scored.jsonl")
    (json_path,) = (cli / "reports").glob("*.json")
    (md_path,) = (cli / "reports").glob("*.md")
    assert json_path.stem == md_path.stem == scored.name.removesuffix(".scored.jsonl")
    assert "gemini" in json_path.stem
    assert provider.model in json_path.stem
    report = json.loads(json_path.read_text("utf-8"))
    assert Path(report["traces_file"]).name == scored.name
    assert len(scored.read_text("utf-8").splitlines()) == 8


def test_no_report_flag_skips_the_report(cli: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _use(monkeypatch, MeteredProvider(cli / "limit.json", None))
    result = CliRunner().invoke(app, ["--provider", "gemini", "--no-report"])
    assert result.exit_code == 0, result.output
    assert not (cli / "reports").exists()
    assert not list((cli / "traces").glob("*.scored.jsonl"))


def test_daily_limit_run_has_no_report_until_resume_completes(
    cli: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = CliRunner()
    provider = MeteredProvider(cli / "limit.json", rpd=3)
    _use(monkeypatch, provider)
    stopped = runner.invoke(app, ["--provider", "gemini"])
    assert stopped.exit_code == 3
    assert not (cli / "reports").exists()
    assert not list((cli / "traces").glob("*.scored.jsonl"))

    provider.set_limit(cli / "next-day.json", rpd=100)
    resumed = runner.invoke(app, ["--provider", "gemini", "--resume"])
    assert resumed.exit_code == 0, resumed.output
    assert len(list((cli / "reports").glob("*.json"))) == 1
    assert len(list((cli / "reports").glob("*.md"))) == 1
    (scored,) = (cli / "traces").glob("*.scored.jsonl")
    assert len(scored.read_text("utf-8").splitlines()) == 8


def _fail_report(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_args: object, **_kwargs: object) -> tuple[Path, Path]:
        raise ReportError("cannot score the traces")

    monkeypatch.setattr(run, "write_report", broken)


def _assert_traces_kept_without_report(cli: Path, expected: int) -> None:
    assert len(_final_traces(cli / "traces")) == expected
    assert not list((cli / "traces").glob("*.scored.jsonl"))
    reports = cli / "reports"
    assert not reports.exists() or not list(reports.glob("*"))


def test_report_failure_exits_1_and_keeps_the_complete_traces(
    cli: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = MeteredProvider(cli / "limit.json", None)
    _use(monkeypatch, provider)
    _fail_report(monkeypatch)
    result = CliRunner().invoke(app, ["--provider", "gemini", "--subset", "smoke"])
    assert result.exit_code == 1
    assert "Report not written: cannot score the traces" in result.output
    assert "Traceback" not in result.output
    assert provider.calls == 8
    assert not list((cli / "traces").glob("*.partial"))
    _assert_traces_kept_without_report(cli, 8)


def test_report_failure_after_resume_has_the_same_behavior(
    cli: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = CliRunner()
    provider = MeteredProvider(cli / "limit.json", rpd=3)
    _use(monkeypatch, provider)
    _fail_report(monkeypatch)
    stopped = runner.invoke(app, ["--provider", "gemini", "--subset", "smoke"])
    assert stopped.exit_code == 3  # the daily limit comes first: no report is attempted
    assert "Report not written" not in stopped.output

    provider.set_limit(cli / "next-day.json", rpd=100)
    resumed = runner.invoke(app, ["--provider", "gemini", "--subset", "smoke", "--resume"])
    assert resumed.exit_code == 1
    assert "Report not written: cannot score the traces" in resumed.output
    assert provider.calls == 8  # 3 + 5, nothing repeated
    assert not list((cli / "traces").glob("*.partial"))
    _assert_traces_kept_without_report(cli, 8)


def _gate_report(
    accuracy: str | None = "75.00",
    invented: int = 0,
    selection: str | None = "87.50",
    judge: str | None = None,
    mode: str = "tools",
) -> dict[str, object]:
    group = {
        "model": "m",
        "mode": mode,
        "numeric_accuracy_pct": accuracy,
        "invented_figures": invented,
        "tool_selection_pct": selection,
        "judge_mean": judge,
    }
    return {"groups": [group]}


GATE = {
    "min_numeric_accuracy_pct": 60,
    "max_invented_figures": 0,
    "min_tool_selection_pct": 75,
    "min_judge_score": 3.0,
}


def test_thresholds_pass_at_and_above_the_limits() -> None:
    assert check_thresholds(_gate_report(), GATE) == []
    assert check_thresholds(_gate_report("60.00", 0, "75.00", "3.00"), GATE) == []


def test_thresholds_fail_below_the_limits() -> None:
    (low,) = check_thresholds(_gate_report(accuracy="59.99"), GATE)
    assert "numeric_accuracy_pct 59.99 is below min_numeric_accuracy_pct 60" in low
    (select_low,) = check_thresholds(_gate_report(selection="74.99"), GATE)
    assert "tool_selection_pct" in select_low
    (judge_low,) = check_thresholds(_gate_report(judge="2.99"), GATE)
    assert "judge_mean 2.99" in judge_low


def test_thresholds_fail_on_invented_figures_in_tools_mode_only() -> None:
    (problem,) = check_thresholds(_gate_report(invented=1), GATE)
    assert "1 invented figure(s)" in problem
    baseline = _gate_report(invented=9, mode="baseline")
    assert check_thresholds(baseline, GATE) == ["No tools-mode results in the report."]


def test_thresholds_fail_when_nothing_was_measured() -> None:
    problems = check_thresholds(_gate_report(accuracy=None, selection=None), GATE)
    assert len(problems) == 2
    assert all("was not measured" in p for p in problems)


def test_check_report_flag_sets_the_exit_code(tmp_path: Path) -> None:
    good = tmp_path / "good.json"
    good.write_text(json.dumps(_gate_report()), encoding="utf-8")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(_gate_report(invented=2)), encoding="utf-8")
    runner = CliRunner()
    assert runner.invoke(app, ["--check-report", str(good)]).exit_code == 0
    failed = runner.invoke(app, ["--check-report", str(bad)])
    assert failed.exit_code == 4
    assert "FAIL: m (tools): 2 invented figure(s)" in failed.output
