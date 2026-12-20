"""Eval report: score traces and write evals/reports/<date>-<provider>-<model>.{md,json}.

The JSON is the source of the site's Evals and Overview screens (see docs/site-data.md). The
report also writes an enriched copy of the traces (`traces_file`) with the per-trace scores the site
needs: question text, category, numeric_correct/numeric_total and the invented figures.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Annotated, Any

import anyio
import typer
from mcp.client import Client

from evals.calibration import LABELS_PATH, agreement, calibration_pairs, load_labels
from evals.golden import GoldenItem, load_golden
from evals.harness import Trace, tool_specs
from evals.judge import JUDGE_CACHE_DIR, default_judge_provider, judge_all
from evals.llm.base import Provider
from evals.score import (
    GroupSummary,
    ScoredTrace,
    dataset_values,
    score_trace,
    summarize_group,
)
from pme_finance_mcp.config import ensure_demo_data
from pme_finance_mcp.data.loader import load_metadata
from pme_finance_mcp.server.app import build_server

EVALS_DIR = Path(__file__).parent
REPORTS_DIR = EVALS_DIR / "reports"
TRACES_DIR = EVALS_DIR / "traces"
DATA_DIR = EVALS_DIR / ".cache" / "demo"

COST_NOTE = (
    "cost_per_question_usd is the real cost (always zero: only free providers). "
    "estimated_cost_per_question_usd is an estimate of what the same tokens would cost on an "
    "equivalent paid model (evals/pricing.py); it was not charged."
)
NO_JUDGE_NOTE = "Judge not run: no judge provider; judge scores are null."
LOCAL_PROVIDER = "ollama"
CLOUD_PROVIDER = "gemini"

app = typer.Typer(add_completion=False)


EXIT_JUDGE_STOPPED = 4  # the judge provider rejected a request; 3 is the daily limit in evals.run


class JudgeStoppedError(Exception):
    """The judge stopped on a provider error; the partial report was written first."""

    def __init__(self, json_path: Path, md_path: Path, reason: str) -> None:
        self.json_path = json_path
        self.md_path = md_path
        self.reason = reason
        super().__init__(reason)


class ReportError(Exception):
    """A problem the user can fix (missing, empty or inconsistent traces)."""


def load_traces(paths: list[Path]) -> list[Trace]:
    traces: list[Trace] = []
    for path in paths:
        if not path.is_file():
            raise ReportError(f"Traces file not found: {path}")
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                traces.append(Trace.model_validate_json(line))
            except ValueError as exc:
                raise ReportError(f"{path}:{number}: not a valid trace: {exc}") from exc
    if not traces:
        raise ReportError("No traces to report on: the traces file is empty. Run evals.run first.")
    return traces


def _tools_version(data_dir: Path) -> str:
    """Same hash that evals.run puts in the cache key: 12 hex chars over the tool specs."""

    async def specs() -> str:
        async with Client(build_server(data_dir)) as mcp:
            tools = await tool_specs(mcp)
        payload = json.dumps([t.model_dump(mode="json") for t in tools], sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()[:12]

    return anyio.run(specs)


def score_all(traces: list[Trace], items: list[GoldenItem], data_dir: Path) -> list[ScoredTrace]:
    by_id = {item.id: item for item in items}
    raw_values = dataset_values(data_dir)
    scored: list[ScoredTrace] = []
    for trace in traces:
        item = by_id.get(trace.question_id)
        if item is None:
            raise ReportError(
                f"Trace for unknown question {trace.question_id!r} (not in golden set)"
            )
        scored.append(score_trace(trace, item, raw_values))
    return scored


def _delta(a: str | None, b: str | None) -> str | None:
    if a is None or b is None:
        return None
    return str((Decimal(a) - Decimal(b)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _compare(label: str, a: GroupSummary, b: GroupSummary) -> dict[str, Any]:
    """`a` is the first named side; deltas are a minus b in percentage points."""
    keys = ("numeric_accuracy_pct", "invented_rate_pct", "avg_input_tokens", "latency_p50_s")
    return {
        "kind": label,
        "a": a.model_dump(include=set(keys) | {"model", "mode"}),
        "b": b.model_dump(include=set(keys) | {"model", "mode"}),
        "delta_numeric_accuracy_pp": _delta(a.numeric_accuracy_pct, b.numeric_accuracy_pct),
        "delta_invented_rate_pp": _delta(a.invented_rate_pct, b.invented_rate_pct),
    }


def build_comparisons(
    groups: list[tuple[str, GroupSummary]],
) -> list[dict[str, Any]]:
    """Baseline x tools per model, and local x Gemini per mode (only when both exist)."""
    result: list[dict[str, Any]] = []
    lookup = {(provider, g.model, g.mode): g for provider, g in groups}
    for provider, model in sorted({(p, g.model) for p, g in groups}):
        tools, baseline = (
            lookup.get((provider, model, "tools")),
            lookup.get((provider, model, "baseline")),
        )
        if tools and baseline:
            entry = _compare("tools_vs_baseline", tools, baseline)
            result.append({**entry, "provider": provider})
    for mode in ("tools", "baseline"):
        local = [g for p, g in groups if p == LOCAL_PROVIDER and g.mode == mode]
        cloud = [g for p, g in groups if p == CLOUD_PROVIDER and g.mode == mode]
        if local and cloud:
            entry = _compare("gemini_vs_local", cloud[0], local[0])
            result.append({**entry, "provider": f"{CLOUD_PROVIDER} vs {LOCAL_PROVIDER}"})
    return result


def _no_judge(eligible: int) -> dict[str, Any]:
    return {"model": None, "judged": 0, "eligible": eligible, "partial": False, "agreement": None}


def build_report(
    traces: list[Trace],
    scored: list[ScoredTrace],
    *,
    traces_file: str,
    data_version: str,
    tools_version: str,
    generated_at: datetime,
    judge: dict[str, Any] | None = None,
    warnings: list[str] | None = None,
    human_labels: int = 0,
) -> dict[str, Any]:
    keys = sorted({(t.provider, t.model, t.mode) for t in traces})
    groups: list[tuple[str, GroupSummary]] = []
    for provider, model, mode in keys:
        members = [
            s
            for s in scored
            if (s.trace.provider, s.trace.model, s.trace.mode) == (provider, model, mode)
        ]
        groups.append((provider, summarize_group(model, mode, members)))
    return {
        "generated_at": generated_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "traces_file": traces_file,
        "providers": [{"provider": p, "model": m} for p, m in sorted({(p, m) for p, m, _ in keys})],
        "data_version": data_version,
        "tools_version": tools_version,
        "groups": [group.model_dump() for _, group in groups],
        "comparisons": build_comparisons(groups),
        "judge": judge or _no_judge(0),
        "judge_agreement_pct": ((judge or {}).get("agreement") or {}).get("within_one_pct"),
        "human_labels": human_labels,
        "warnings": warnings or [],
        "cost_note": COST_NOTE,
    }


def enriched_trace_lines(scored: list[ScoredTrace], items: list[GoldenItem]) -> list[str]:
    questions = {item.id: item.question for item in items}
    lines: list[str] = []
    for s in scored:
        payload = s.trace.model_dump(mode="json")
        payload.update(
            question=questions[s.trace.question_id],
            category=s.category,
            numeric_correct=s.numeric.correct,
            numeric_total=s.numeric.total,
            invented=list(s.provenance.ungrounded),
            judge_score=s.judge.verdict.score if s.judge else None,
            judge_rationale=s.judge.verdict.rationale if s.judge else None,
        )
        lines.append(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return lines


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")


def report_stem(traces: list[Trace], generated_at: datetime) -> str:
    pairs = sorted({(t.provider or "unknown", t.model) for t in traces})
    parts = "-".join(_slug(f"{provider}-{model}") for provider, model in pairs)
    return f"{generated_at.astimezone(UTC):%Y-%m-%d}-{parts}"


def _cell(value: object) -> str:
    return "—" if value is None else str(value)


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Eval report ({report['generated_at']})",
        "",
        f"- Data version: `{report['data_version']}`; tools version: `{report['tools_version']}`",
        f"- Traces: `{report['traces_file']}`",
        "- Models: " + ", ".join(f"{p['provider']}/{p['model']}" for p in report["providers"]),
        f"- Judge ({_cell(report['judge']['model'])}): scored {report['judge']['judged']} of "
        f"{report['judge']['eligible']} traces"
        + (" (partial)" if report["judge"]["partial"] else ""),
        f"- Judge agreement with human labels (within 1 point): "
        f"{_cell(report['judge_agreement_pct'])} ({report['human_labels']} human labels)",
        *[f"- **Warning:** {w}" for w in report["warnings"]],
        "",
        "## Results per model and mode",
        "",
        "| Model | Mode | Questions | Traces | Numeric accuracy % | All keys correct % | "
        "Invented % (figures) | Refusals ok % | Tool selection % | Avg tool calls | "
        "Judge mean (std) | Errors |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for g in report["groups"]:
        judge = _cell(g["judge_mean"]) + (f" ({g['judge_std']})" if g["judge_mean"] else "")
        lines.append(
            f"| {g['model']} | {g['mode']} | {g['questions']} | {g['traces']} | "
            f"{_cell(g['numeric_accuracy_pct'])} | {_cell(g['all_keys_correct_pct'])} | "
            f"{_cell(g['invented_rate_pct'])} ({g['invented_figures']}/{g['figures_total']}) | "
            f"{_cell(g['refusals_ok_pct'])} | {_cell(g['tool_selection_pct'])} | "
            f"{_cell(g['avg_tool_calls'])} | {judge} | {g['errors']} |"
        )
    lines += [
        "",
        "## Repeats, tokens, latency and cost",
        "",
        "| Model | Mode | Accuracy by repeat (mean ± std) | Avg tokens in/out | "
        "Latency p50 / p95 (s) | Cost per question (USD) | "
        "Cost per question if paid (USD, estimated) |",
        "|---|---|---|---|---|---|---|",
    ]
    for g in report["groups"]:
        lines.append(
            f"| {g['model']} | {g['mode']} | {_cell(g['accuracy_by_repeat_mean'])} ± "
            f"{_cell(g['accuracy_by_repeat_std'])} | {g['avg_input_tokens']} / "
            f"{g['avg_output_tokens']} | {_cell(g['latency_p50_s'])} / "
            f"{_cell(g['latency_p95_s'])} | {g['cost_per_question_usd']} | "
            f"{g['estimated_cost_per_question_usd']} (estimated) |"
        )
    categories = sorted({c for g in report["groups"] for c in g["accuracy_by_category"]})
    if categories:
        lines += [
            "",
            "## Numeric accuracy % by category",
            "",
            "| Model | Mode | " + " | ".join(categories) + " |",
            "|---|---|" + "---|" * len(categories),
        ]
        for g in report["groups"]:
            cells = " | ".join(_cell(g["accuracy_by_category"].get(c)) for c in categories)
            lines.append(f"| {g['model']} | {g['mode']} | {cells} |")
    if report["comparisons"]:
        lines += [
            "",
            "## Comparisons",
            "",
            "| Comparison | Provider | A | B | Δ accuracy (pp) | Δ invented rate (pp) |",
            "|---|---|---|---|---|---|",
        ]
        for c in report["comparisons"]:
            a, b = c["a"], c["b"]
            lines.append(
                f"| {c['kind']} | {c['provider']} | {a['model']} {a['mode']} "
                f"({_cell(a['numeric_accuracy_pct'])}%) | {b['model']} {b['mode']} "
                f"({_cell(b['numeric_accuracy_pct'])}%) | "
                f"{_cell(c['delta_numeric_accuracy_pp'])} | {_cell(c['delta_invented_rate_pp'])} |"
            )
    lines += ["", f"> {report['cost_note']}", ""]
    return "\n".join(lines)


def _apply_judge(
    scored: list[ScoredTrace],
    items: list[GoldenItem],
    provider: Provider | None,
    note: str,
    cache_dir: Path,
) -> tuple[list[ScoredTrace], dict[str, Any], list[str], str | None]:
    eligible = sum(s.trace.error is None for s in scored)
    if provider is None:
        return scored, _no_judge(eligible), [note], None
    by_id = {item.id: item for item in items}
    batch = anyio.run(
        judge_all, provider, [(by_id[s.trace.question_id], s.trace) for s in scored], cache_dir
    )
    judged = [
        s.model_copy(update={"judge": result})
        for s, result in zip(scored, batch.results, strict=True)
    ]
    typer.echo(f"Judge scores: {batch.cached} from the cache, {batch.requested} new judge requests")
    warnings: list[str] = []
    missing = batch.eligible - batch.judged
    if batch.daily_limit_reached:
        warnings.append(
            f"Judge daily limit reached: {batch.judged} of {batch.eligible} traces scored; "
            "the report is partial. Run evals.report again tomorrow: cached scores are kept."
        )
    elif batch.stop_reason is not None:
        warnings.append(
            f"Judge stopped: {batch.stop_reason}. {batch.judged} of {batch.eligible} traces "
            "scored; the report is partial and cached scores are kept. Fix the request, then "
            "run evals.report again."
        )
    elif missing:
        warnings.append(
            f"{missing} judge replies were unavailable or invalid; those scores are null."
        )
    info = {
        "model": provider.model,
        "judged": batch.judged,
        "eligible": batch.eligible,
        "partial": missing > 0,
        "agreement": None,
    }
    return judged, info, warnings, batch.stop_reason


def write_report(
    trace_paths: list[Path],
    *,
    data_dir: Path,
    reports_dir: Path = REPORTS_DIR,
    traces_dir: Path = TRACES_DIR,
    now: datetime | None = None,
    items: list[GoldenItem] | None = None,
    judge_provider: Provider | None = None,
    judge_note: str = NO_JUDGE_NOTE,
    judge_cache_dir: Path = JUDGE_CACHE_DIR,
    labels_path: Path = LABELS_PATH,
) -> tuple[Path, Path]:
    """Score the traces, optionally judge them, and write the report files.

    Without ``judge_provider`` no model is called: judge scores stay null and a warning says why.
    """
    generated_at = now or datetime.now(UTC)
    golden = items if items is not None else load_golden()
    traces = load_traces(trace_paths)
    scored = score_all(traces, golden, data_dir)
    scored, judge_info, warnings, stop_reason = _apply_judge(
        scored, golden, judge_provider, judge_note, judge_cache_dir
    )
    labels = load_labels(labels_path)
    pairs = calibration_pairs(labels, scored)
    if pairs:
        judge_info["agreement"] = json.loads(agreement(pairs).model_dump_json())
    stem = report_stem(traces, generated_at)
    reports_dir.mkdir(parents=True, exist_ok=True)
    traces_dir.mkdir(parents=True, exist_ok=True)
    traces_path = traces_dir / f"{stem}.scored.jsonl"
    traces_path.write_text(
        "\n".join(enriched_trace_lines(scored, golden)) + "\n", encoding="utf-8", newline="\n"
    )
    root = reports_dir.parent.parent
    try:
        traces_file = Path(os.path.relpath(traces_path, root)).as_posix()
    except ValueError:
        traces_file = traces_path.name
    report = build_report(
        traces,
        scored,
        traces_file=traces_file,
        data_version=load_metadata(data_dir).data_version,
        tools_version=_tools_version(data_dir),
        generated_at=generated_at,
        judge=judge_info,
        warnings=warnings,
        human_labels=len(labels),
    )
    json_path = reports_dir / f"{stem}.json"
    md_path = reports_dir / f"{stem}.md"
    json_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    md_path.write_text(render_markdown(report), encoding="utf-8", newline="\n")
    if stop_reason is not None:
        raise JudgeStoppedError(json_path, md_path, stop_reason)
    return json_path, md_path


@app.command()
def main(
    traces: Annotated[
        list[Path], typer.Option("--traces", help="Traces .jsonl; repeat to compare runs.")
    ],
    use_judge: Annotated[
        bool,
        typer.Option(
            "--judge/--no-judge",
            help="Score the answers with the free Gemini judge if a key is set.",
        ),
    ] = True,
) -> None:
    """Write the Markdown and JSON report for one or more traces files."""
    provider = default_judge_provider() if use_judge else None
    note = (
        "Judge not run: --no-judge; judge scores are null."
        if not use_judge
        else "Judge not run: GEMINI_API_KEY is not set; judge scores are null."
    )
    try:
        json_path, md_path = write_report(
            traces,
            data_dir=ensure_demo_data(DATA_DIR),
            judge_provider=provider,
            judge_note=note,
        )
    except JudgeStoppedError as stopped:
        typer.echo(f"Judge stopped: {stopped.reason}")
        typer.echo(f"{stopped.json_path}\n{stopped.md_path}")
        for warning in json.loads(stopped.json_path.read_text("utf-8"))["warnings"]:
            typer.echo(f"Warning: {warning}")
        raise typer.Exit(EXIT_JUDGE_STOPPED) from stopped
    except ReportError as exc:
        typer.echo(f"Error: {exc}")
        raise typer.Exit(1) from exc
    typer.echo(f"{json_path}\n{md_path}")
    for warning in json.loads(json_path.read_text("utf-8"))["warnings"]:
        typer.echo(f"Warning: {warning}")


if __name__ == "__main__":
    app()
