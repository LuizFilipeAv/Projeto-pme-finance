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
from evals.report import ReportError, app, load_traces, score_all, write_report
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
    json_path, md_path = write_report(
        [local, cloud],
        data_dir=demo_dir,
        reports_dir=evals_dir / "reports",
        traces_dir=evals_dir / "traces",
        now=NOW,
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
