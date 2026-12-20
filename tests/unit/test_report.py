"""Eval report metrics, checked against values computed by hand from 4 synthetic traces."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest
from typer.testing import CliRunner

from evals import report
from evals.golden import load_golden
from evals.harness import ToolCall, Trace
from evals.judge import JudgeResult, JudgeVerdict
from evals.llm.base import (
    ChatResponse,
    DailyLimitReachedError,
    Message,
    RequestRejectedError,
    ToolSpec,
    Usage,
)
from evals.report import (
    EXIT_JUDGE_STOPPED,
    JudgeStoppedError,
    ReportError,
    app,
    load_traces,
    score_all,
    write_report,
)
from evals.score import ScoredTrace, percentile, summarize_group
from pme_finance_mcp.data.loader import load_metadata
from pme_finance_mcp.site_export import export_evals

NOW = datetime(2026, 12, 12, 9, 30, tzinfo=UTC)


def _call(output: str = '{"gross": 1395300, "result": 252553.12, "margin": 18.49}') -> ToolCall:
    return ToolCall(name="get_income_statement", arguments={}, output=output, is_error=False)


def _trace(
    qid: str,
    repeat: int,
    answer: dict[str, object] | None,
    *,
    provider: str = "ollama",
    model: str = "m",
    mode: str = "tools",
    calls: int = 1,
    text: str = "",
    latency: float,
    tokens: int,
    estimated: str,
) -> Trace:
    return Trace.model_validate(
        {
            "question_id": qid,
            "provider": provider,
            "model": model,
            "mode": mode,
            "repeat": repeat,
            "final_text": text,
            "answer_json": answer,
            "tool_calls": [_call() for _ in range(calls)],
            "input_tokens": tokens,
            "output_tokens": tokens // 10,
            "cost_usd": "0",
            "estimated_cost_usd": estimated,
            "latency_s": latency,
        }
    )


def _tools_traces() -> list[Trace]:
    return [
        # q001 (1 key): correct, 1 grounded figure.
        _trace(
            "q001", 0, {"gross_revenue_brl": 1395300}, latency=1.0, tokens=1000, estimated="0.0002"
        ),
        # q002 (2 keys): result right, margin wrong; the 10 pct figure is invented.
        _trace(
            "q002",
            0,
            {"operating_result_brl": 252553.12, "operating_margin_pct": 10},
            latency=2.0,
            tokens=2000,
            estimated="0.0004",
        ),
        # q001 repeat 1: wrong value (invented), and no tool was called.
        _trace(
            "q001",
            1,
            {"gross_revenue_brl": 1000000},
            calls=0,
            latency=3.0,
            tokens=3000,
            estimated="0.0006",
        ),
        # q041 (refusal): no figures, no calls.
        _trace(
            "q041",
            0,
            None,
            calls=0,
            text="Não há dados.",
            latency=4.0,
            tokens=4000,
            estimated="0.0008",
        ),
    ]


def _scored(traces: list[Trace], demo_dir: Path) -> list[ScoredTrace]:
    return score_all(traces, load_golden(), demo_dir)


def test_tools_group_metrics_match_hand_computed_values(demo_dir: Path) -> None:
    group = summarize_group("m", "tools", _scored(_tools_traces(), demo_dir))
    # keys: 1/1 + 1/2 + 0/1 over the three numeric traces = 2/4
    assert (group.questions, group.traces) == (3, 4)
    assert group.numeric_accuracy_pct == "50.00"
    assert group.all_keys_correct_pct == "33.33"  # only the first trace has every key right
    assert group.accuracy_by_category == {"dre": "50.00"}
    # repeat 0: 2 of 3 keys = 66.67; repeat 1: 0 of 1 = 0. mean 33.33; sample std 66.67 / sqrt 2
    assert group.accuracy_by_repeat_mean == "33.33"
    assert group.accuracy_by_repeat_std == "47.14"
    assert (group.figures_total, group.invented_figures) == (4, 2)
    assert group.invented_rate_pct == "50.00"
    assert group.refusals_ok_pct == "100.00"
    assert group.tool_selection_pct == "66.67"  # 2 of the 3 traces with expected tools
    assert group.avg_tool_calls == "0.50"
    assert (group.avg_input_tokens, group.avg_output_tokens) == (2500, 250)
    assert group.cost_per_question_usd == "0.000000"
    assert group.estimated_cost_per_question_usd == "0.000500"  # (2+4+6+8)/4 = 5 in 1e-4
    assert (group.latency_p50_s, group.latency_p95_s) == ("2.000", "4.000")
    assert group.errors == 0
    assert (group.judge_mean, group.judge_std) == (None, None)


def test_baseline_group_has_no_tool_metrics(demo_dir: Path) -> None:
    traces = [
        _trace("q001", 0, {"gross_revenue_brl": 1395300}, mode="baseline", calls=0,
               latency=1.0, tokens=100, estimated="0"),
        _trace("q002", 0, {"operating_result_brl": 777777.77, "operating_margin_pct": 55.55},
               mode="baseline", calls=0, latency=1.0, tokens=100, estimated="0"),
    ]  # fmt: skip
    group = summarize_group("m", "baseline", _scored(traces, demo_dir))
    assert group.numeric_accuracy_pct == "33.33"  # 1 of 3 keys
    assert group.invented_rate_pct == "66.67"  # 2 of 3 figures are neither raw nor expected values
    assert (group.tool_selection_pct, group.avg_tool_calls) == (None, None)


def test_percentile_uses_nearest_rank() -> None:
    values = [Decimal(n) for n in range(1, 21)]
    assert percentile(values, 50) == Decimal(10)  # rank ceil(50 * 20 / 100) = 10
    assert percentile(values, 95) == Decimal(19)  # rank ceil(95 * 20 / 100) = 19
    assert percentile([Decimal("7")], 95) == Decimal(7)
    assert percentile([], 50) is None


def test_judge_mean_and_std_when_scores_exist(demo_dir: Path) -> None:
    scored = _scored(_tools_traces()[:3], demo_dir)
    verdicts = [4, 5, 3]
    judged = [
        s.model_copy(
            update={
                "judge": JudgeResult(
                    verdict=JudgeVerdict(score=score, rationale="r", unsupported_claims=[]),
                    input_tokens=1,
                    output_tokens=1,
                    cost_usd="0",
                )
            }
        )
        for s, score in zip(scored, verdicts, strict=True)
    ]
    group = summarize_group("m", "tools", judged)
    assert (group.judge_mean, group.judge_std) == ("4.00", "1.00")


def test_error_traces_are_counted_and_score_zero(demo_dir: Path) -> None:
    broken = _trace("q001", 0, None, calls=0, latency=1.0, tokens=10, estimated="0")
    broken.error = "Ollama request failed"
    group = summarize_group("m", "tools", _scored([broken], demo_dir))
    assert group.errors == 1
    assert group.numeric_accuracy_pct == "0.00"


def _write_jsonl(path: Path, traces: list[Trace]) -> Path:
    path.write_text("".join(t.model_dump_json() + "\n" for t in traces), encoding="utf-8")
    return path


def _all_traces() -> list[Trace]:
    baseline = [
        _trace("q001", 0, {"gross_revenue_brl": 1395300}, mode="baseline", calls=0,
               latency=1.0, tokens=100, estimated="0"),
        _trace("q002", 0, {"operating_result_brl": 777777.77, "operating_margin_pct": 55.55},
               mode="baseline", calls=0, latency=1.0, tokens=100, estimated="0"),
    ]  # fmt: skip
    gemini = [
        _trace("q001", 0, {"gross_revenue_brl": 1395300}, provider="gemini", model="g",
               latency=1.0, tokens=100, estimated="0"),
    ]  # fmt: skip
    return [*_tools_traces(), *baseline, *gemini]


def test_report_json_comparisons_and_files(demo_dir: Path, tmp_path: Path) -> None:
    local = _write_jsonl(tmp_path / "a.jsonl", _tools_traces() + _all_traces()[4:6])
    cloud = _write_jsonl(tmp_path / "b.jsonl", _all_traces()[6:])
    evals_dir = tmp_path / "evals"
    (tmp_path / "no-labels.yaml").write_text("[]\n", encoding="utf-8")
    json_path, md_path = write_report(
        [local, cloud],
        data_dir=demo_dir,
        reports_dir=evals_dir / "reports",
        traces_dir=evals_dir / "traces",
        now=NOW,
        labels_path=tmp_path / "no-labels.yaml",
    )
    assert json_path.name == "2026-12-12-gemini-g-ollama-m.json"
    data = json.loads(json_path.read_text("utf-8"))
    assert data["generated_at"] == "2026-12-12T09:30:00Z"
    assert data["providers"] == [
        {"provider": "gemini", "model": "g"},
        {"provider": "ollama", "model": "m"},
    ]
    assert data["data_version"] == load_metadata(demo_dir).data_version
    assert len(data["tools_version"]) == 12
    assert (data["judge_agreement_pct"], data["human_labels"]) == (None, 0)
    assert data["traces_file"] == "evals/traces/2026-12-12-gemini-g-ollama-m.scored.jsonl"
    assert [(g["model"], g["mode"]) for g in data["groups"]] == [
        ("g", "tools"),
        ("m", "baseline"),
        ("m", "tools"),
    ]
    by_kind = {c["kind"]: c for c in data["comparisons"]}
    assert by_kind["tools_vs_baseline"]["delta_numeric_accuracy_pp"] == "16.67"  # 50.00 - 33.33
    assert by_kind["tools_vs_baseline"]["delta_invented_rate_pp"] == "-16.67"  # 50.00 - 66.67
    assert by_kind["gemini_vs_local"]["delta_numeric_accuracy_pp"] == "50.00"  # 100.00 - 50.00
    assert by_kind["gemini_vs_local"]["delta_invented_rate_pp"] == "-50.00"  # 0.00 - 50.00
    markdown = md_path.read_text("utf-8")
    assert "(estimated)" in markdown
    assert "| m | tools | 3 | 4 | 50.00 |" in markdown


def test_export_evals_reads_the_report_and_its_traces(demo_dir: Path, tmp_path: Path) -> None:
    source = _write_jsonl(tmp_path / "run.jsonl", _tools_traces())
    evals_dir = tmp_path / "evals"
    write_report(
        [source],
        data_dir=demo_dir,
        reports_dir=evals_dir / "reports",
        traces_dir=evals_dir / "traces",
        now=NOW,
    )
    exported = export_evals(evals_dir)
    assert exported["status"] == "ready"
    exported_traces = cast(list[dict[str, Any]], exported["traces"])
    traces = {(t["question_id"], t["mode"]): t for t in exported_traces}
    assert sorted(traces) == [("q001", "tools"), ("q002", "tools"), ("q041", "tools")]
    q002 = traces[("q002", "tools")]
    assert q002["category"] == "dre"
    assert q002["question"] == next(i.question for i in load_golden() if i.id == "q002")
    assert (q002["numeric_correct"], q002["numeric_total"]) == (1, 2)
    assert q002["invented"] == ["10"]
    assert q002["tool_calls"] == [{"name": "get_income_statement", "arguments": {}}]
    assert traces[("q041", "tools")]["numeric_total"] == 0
    report_body = cast(dict[str, Any], exported["report"])
    assert report_body["groups"][0]["numeric_accuracy_pct"] == "50.00"


def test_enriched_traces_can_be_read_back(demo_dir: Path, tmp_path: Path) -> None:
    source = _write_jsonl(tmp_path / "run.jsonl", _tools_traces())
    evals_dir = tmp_path / "evals"
    write_report(
        [source], data_dir=demo_dir, reports_dir=evals_dir / "reports",
        traces_dir=evals_dir / "traces", now=NOW,
    )  # fmt: skip
    (scored_file,) = (evals_dir / "traces").glob("*.scored.jsonl")
    assert len(load_traces([scored_file])) == 4


def test_empty_or_missing_traces_give_a_clear_error(tmp_path: Path) -> None:
    empty = tmp_path / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ReportError, match="empty"):
        load_traces([empty])
    with pytest.raises(ReportError, match="not found"):
        load_traces([tmp_path / "missing.jsonl"])


def test_unknown_question_is_reported(demo_dir: Path) -> None:
    trace = _trace("q999", 0, None, latency=1.0, tokens=1, estimated="0")
    with pytest.raises(ReportError, match="q999"):
        score_all([trace], load_golden(), demo_dir)


def test_cli_reports_errors_without_a_stack_trace(
    demo_dir: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(report, "ensure_demo_data", lambda _path: demo_dir)
    empty = tmp_path / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    result = CliRunner().invoke(app, ["--traces", str(empty)])
    assert result.exit_code == 1
    assert "Error: No traces to report on" in result.output
    assert "Traceback" not in result.output


class ScriptedJudge:
    """Fake judge provider: replies with the scores in order; daily limit after `limit` calls."""

    name = "gemini"
    model = "fake-judge"

    def __init__(self, scores: list[object], limit: int | None = None) -> None:
        self.scores = scores
        self.limit = limit
        self.calls = 0

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> ChatResponse:
        if self.limit is not None and self.calls >= self.limit:
            raise DailyLimitReachedError()
        score = self.scores[self.calls]
        self.calls += 1
        text = (
            score
            if isinstance(score, str)
            else f'{{"score": {score}, "rationale": "why{score}", "unsupported_claims": []}}'
        )
        return ChatResponse(
            text=text, stop="end", usage=Usage(input_tokens=5, output_tokens=1), latency_s=0
        )


def _judged_report(
    demo_dir: Path, tmp_path: Path, provider: ScriptedJudge | None, **extra: Any
) -> dict[str, Any]:
    source = _write_jsonl(tmp_path / "run.jsonl", _tools_traces())
    (tmp_path / "no-labels.yaml").write_text("[]\n", encoding="utf-8")
    json_path, _ = write_report(
        [source],
        data_dir=demo_dir,
        reports_dir=tmp_path / "evals" / "reports",
        traces_dir=tmp_path / "evals" / "traces",
        now=NOW,
        judge_provider=provider,
        judge_cache_dir=tmp_path / "judge-cache",
        labels_path=extra.pop("labels_path", tmp_path / "no-labels.yaml"),
    )
    return cast(dict[str, Any], json.loads(json_path.read_text("utf-8")))


def test_judge_scores_feed_group_mean_std_and_scored_traces(demo_dir: Path, tmp_path: Path) -> None:
    data = _judged_report(demo_dir, tmp_path, ScriptedJudge([4, 5, 3, 2]))
    # mean (4+5+3+2)/4 = 3.50; sample variance (0.25+2.25+0.25+2.25)/3 = 5/3 -> std 1.29
    (group,) = data["groups"]
    assert (group["judge_mean"], group["judge_std"]) == ("3.50", "1.29")
    assert data["judge"] == {
        "model": "fake-judge",
        "judged": 4,
        "eligible": 4,
        "partial": False,
        "agreement": None,
    }
    assert data["warnings"] == []
    scored_path = tmp_path / "evals" / "traces" / "2026-12-12-ollama-m.scored.jsonl"
    lines = [json.loads(line) for line in scored_path.read_text("utf-8").splitlines()]
    assert [line["judge_score"] for line in lines] == [4, 5, 3, 2]
    assert lines[0]["judge_rationale"] == "why4"


def test_second_report_makes_no_judge_calls(demo_dir: Path, tmp_path: Path) -> None:
    first = ScriptedJudge([4, 5, 3, 2])
    _judged_report(demo_dir, tmp_path, first)
    assert first.calls == 4
    second = ScriptedJudge([])
    data = _judged_report(demo_dir, tmp_path, second)
    assert second.calls == 0
    assert data["groups"][0]["judge_mean"] == "3.50"


def test_daily_limit_gives_a_partial_report_with_a_warning(demo_dir: Path, tmp_path: Path) -> None:
    data = _judged_report(demo_dir, tmp_path, ScriptedJudge([4, 2], limit=2))
    assert data["groups"][0]["judge_mean"] == "3.00"
    assert data["judge"]["partial"] is True
    assert (data["judge"]["judged"], data["judge"]["eligible"]) == (2, 4)
    (warning,) = data["warnings"]
    assert "2 of 4" in warning
    assert "tomorrow" in warning
    markdown = (tmp_path / "evals" / "reports" / "2026-12-12-ollama-m.md").read_text("utf-8")
    assert "scored 2 of 4 traces (partial)" in markdown
    assert "tomorrow" in markdown


BAD_REQUEST = "Gemini returned HTTP 400: INVALID_ARGUMENT: Invalid JSON payload received."


class RejectingJudge(ScriptedJudge):
    """Judge that answers twice, then the API rejects the request with HTTP 400."""

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> ChatResponse:
        if self.calls == 2:
            self.calls += 1
            raise RequestRejectedError(BAD_REQUEST)
        return await super().chat(messages, tools, max_tokens=max_tokens)


def test_a_rejected_request_stops_the_judge_and_still_writes_a_partial_report(
    demo_dir: Path, tmp_path: Path
) -> None:
    fake = RejectingJudge([4, 2, 5, 5])
    with pytest.raises(JudgeStoppedError, match="HTTP 400") as stopped:
        _judged_report(demo_dir, tmp_path, fake)
    assert fake.calls == 3  # the 4th trace is never sent
    assert len(list((tmp_path / "judge-cache").glob("*.json"))) == 2
    data = json.loads(stopped.value.json_path.read_text("utf-8"))
    assert stopped.value.md_path.is_file()
    assert (data["judge"]["judged"], data["judge"]["eligible"]) == (2, 4)
    assert data["judge"]["partial"] is True
    assert data["groups"][0]["judge_mean"] == "3.00"
    (warning,) = data["warnings"]
    assert "Judge stopped" in warning
    assert "HTTP 400" in warning
    assert "2 of 4" in warning
    # the next run reuses the cached scores and only asks for the traces still missing
    again = ScriptedJudge([5, 5])
    assert _judged_report(demo_dir, tmp_path, again)["judge"]["judged"] == 4
    assert again.calls == 2


def test_cli_stops_cleanly_on_a_rejected_request(
    cli_report: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = RejectingJudge([4, 2, 5, 5])
    monkeypatch.setattr(report, "default_judge_provider", lambda: fake)
    result = CliRunner().invoke(app, ["--traces", str(cli_report), "--judge"])
    assert result.exit_code == EXIT_JUDGE_STOPPED == 4
    assert f"Judge stopped: {BAD_REQUEST}" in result.output.splitlines()
    assert "Traceback" not in result.output
    assert "Warning: Judge stopped" in result.output
    assert fake.calls == 3
    (json_path,) = (tmp_path / "evals" / "reports").glob("*.json")
    assert json.loads(json_path.read_text("utf-8"))["judge"]["judged"] == 2


def test_without_a_judge_scores_are_null_with_a_warning(demo_dir: Path, tmp_path: Path) -> None:
    data = _judged_report(demo_dir, tmp_path, None)
    assert data["groups"][0]["judge_mean"] is None
    assert data["judge"]["judged"] == 0
    assert data["judge"]["model"] is None
    assert data["judge_agreement_pct"] is None
    assert len(data["warnings"]) == 1
    assert "Judge not run" in data["warnings"][0]


def test_invalid_judge_reply_makes_only_that_score_null(demo_dir: Path, tmp_path: Path) -> None:
    data = _judged_report(
        demo_dir, tmp_path, ScriptedJudge([4, "not json", "still not json", 2, 5])
    )
    assert data["groups"][0]["judge_mean"] == "3.67"  # (4+2+5)/3
    assert (data["judge"]["judged"], data["judge"]["eligible"]) == (3, 4)
    assert "1 judge replies" in data["warnings"][0]


def test_agreement_with_human_labels_reaches_the_report(demo_dir: Path, tmp_path: Path) -> None:
    labels = tmp_path / "labels.yaml"
    labels.write_text(
        "- {question_id: q001, model: m, mode: tools, repeat: 0, human_score: 5}\n"
        "- {question_id: q002, model: m, mode: tools, repeat: 0, human_score: 2}\n"
        "- {question_id: q041, model: m, mode: tools, repeat: 0, human_score: 4}\n"
        "- {question_id: q001, model: m, mode: tools, repeat: 1, human_score: null}\n",
        encoding="utf-8",
    )
    data = _judged_report(demo_dir, tmp_path, ScriptedJudge([4, 5, 3, 2]), labels_path=labels)
    # judge: q001 r0 = 4, q002 = 5, q041 = 2. Pairs (5,4) (2,5) (4,2): diffs 1, 3, 2.
    # Within one point: 1 of 3 = 33.33%. Exact 0.00. Mean abs diff 6/3 = 2.00.
    assert data["human_labels"] == 3
    assert data["judge_agreement_pct"] == "33.33"
    agreement = data["judge"]["agreement"]
    assert (agreement["n"], agreement["exact_pct"], agreement["mean_abs_diff"]) == (
        3,
        "0.00",
        "2.00",
    )


@pytest.fixture
def cli_report(demo_dir: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    source = _write_jsonl(tmp_path / "run.jsonl", _tools_traces())
    monkeypatch.setattr(report, "ensure_demo_data", lambda _path: demo_dir)
    real = report.write_report

    def into_tmp(paths: list[Path], **kwargs: Any) -> tuple[Path, Path]:
        kwargs.update(
            reports_dir=tmp_path / "evals" / "reports",
            traces_dir=tmp_path / "evals" / "traces",
            judge_cache_dir=tmp_path / "judge-cache",
        )
        return real(paths, **kwargs)

    monkeypatch.setattr(report, "write_report", into_tmp)
    return source


def test_cli_without_a_key_writes_a_report_and_warns(
    cli_report: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    result = CliRunner().invoke(app, ["--traces", str(cli_report)])
    assert result.exit_code == 0, result.output
    assert "GEMINI_API_KEY" in result.output
    assert "Warning" in result.output
    (json_path,) = (tmp_path / "evals" / "reports").glob("*.json")
    assert json.loads(json_path.read_text("utf-8"))["groups"][0]["judge_mean"] is None


def test_cli_judge_flag_uses_the_default_provider_and_no_judge_skips_it(
    cli_report: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = ScriptedJudge([4, 4, 4, 4])
    monkeypatch.setattr(report, "default_judge_provider", lambda: fake)
    skipped = CliRunner().invoke(app, ["--traces", str(cli_report), "--no-judge"])
    assert skipped.exit_code == 0
    assert fake.calls == 0
    assert "--no-judge" in skipped.output
    judged = CliRunner().invoke(app, ["--traces", str(cli_report), "--judge"])
    assert judged.exit_code == 0, judged.output
    assert fake.calls == 4
    (json_path,) = (tmp_path / "evals" / "reports").glob("*.json")
    assert json.loads(json_path.read_text("utf-8"))["groups"][0]["judge_mean"] == "4.00"


def test_cli_two_runs_with_a_full_judge_cache_make_no_provider_call(
    cli_report: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    gemini = [
        _trace("q001", 0, {"gross_revenue_brl": 1395300}, provider="gemini", model="g",
               latency=1.0, tokens=100, estimated="0"),
        _trace("q002", 0, {"operating_result_brl": 252553.12, "operating_margin_pct": 18.49},
               provider="gemini", model="g", latency=1.0, tokens=100, estimated="0"),
    ]  # fmt: skip
    second_run = _write_jsonl(tmp_path / "run-b.jsonl", gemini)
    args = ["--traces", str(cli_report), "--traces", str(second_run), "--judge"]

    first = ScriptedJudge([4] * 6)
    monkeypatch.setattr(report, "default_judge_provider", lambda: first)
    done = CliRunner().invoke(app, args)
    assert done.exit_code == 0, done.output
    assert first.calls == 6
    assert "Judge scores: 0 from the cache, 6 new judge requests" in done.output

    again = ScriptedJudge([])  # would raise IndexError on any call
    monkeypatch.setattr(report, "default_judge_provider", lambda: again)
    cached = CliRunner().invoke(app, args)
    assert cached.exit_code == 0, cached.output
    assert again.calls == 0
    assert "Judge scores: 6 from the cache, 0 new judge requests" in cached.output
    (json_path,) = (tmp_path / "evals" / "reports").glob("*.json")
    data = json.loads(json_path.read_text("utf-8"))
    assert (data["judge"]["judged"], data["judge"]["eligible"]) == (6, 6)
    assert data["judge"]["partial"] is False
    (scored_path,) = (tmp_path / "evals" / "traces").glob("*.scored.jsonl")
    lines = [json.loads(line) for line in scored_path.read_text("utf-8").splitlines()]
    assert len(lines) == 6
    assert {line["judge_score"] for line in lines} == {4}
