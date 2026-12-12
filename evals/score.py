"""Score traces with the deterministic checks (and optionally the judge).

Grounding sources differ by mode:
- tools: only numbers returned by the tools of that conversation. Anything else is invented.
- baseline: the model saw the raw data, so a figure counts as grounded when it is a raw value of
  the dataset or one of the question's correct answers. A wrong computed number is invented.
  This is deliberately generous to the baseline.
"""

from __future__ import annotations

import csv
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

from pydantic import BaseModel

from evals.checks.numeric import NumericResult, check_numeric
from evals.checks.provenance import ProvenanceResult, check_provenance, tool_values
from evals.checks.tool_selection import ToolSelectionResult, check_tool_selection
from evals.golden import GoldenItem
from evals.harness import Trace
from evals.judge import JudgeResult
from pme_finance_mcp.data.schema import TABLES


class ScoredTrace(BaseModel):
    trace: Trace
    category: str
    numeric: NumericResult
    provenance: ProvenanceResult
    tool_selection: ToolSelectionResult | None
    judge: JudgeResult | None = None


def dataset_values(data_dir: Path) -> set[Decimal]:
    """Every number in the CSV tables, plus value / 100 for cent columns."""
    values: set[Decimal] = set()
    for table in TABLES:
        with (data_dir / f"{table}.csv").open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                for column, raw in row.items():
                    try:
                        number = Decimal(raw)
                    except (InvalidOperation, TypeError):
                        continue
                    values.add(number)
                    if column.endswith("_cents"):
                        values.add(number / 100)
    return values


def expected_values(item: GoldenItem) -> set[Decimal]:
    values: set[Decimal] = set()
    for expected in item.values.values():
        if expected.kind != "text":
            values.add(Decimal(expected.value))
    return values


def score_trace(trace: Trace, item: GoldenItem, raw_values: set[Decimal]) -> ScoredTrace:
    if trace.mode == "tools":
        sources = tool_values(trace)
        selection: ToolSelectionResult | None = check_tool_selection(item, trace)
    else:
        sources = raw_values | expected_values(item)
        selection = None
    return ScoredTrace(
        trace=trace,
        category=item.category,
        numeric=check_numeric(item, trace),
        provenance=check_provenance(trace, sources),
        tool_selection=selection,
    )


# --- Aggregation per (model, mode) group -----------------------------------------------------
#
# Rounding rules (documented in docs/site-data.md): all numbers are Decimal, never float.
# Percentages and averages round half up to 2 decimals, latencies to 3, money to 6.

_PCT = Decimal("0.01")
_SEC = Decimal("0.001")
_USD = Decimal("0.000001")


def _round(value: Decimal, step: Decimal) -> str:
    return str(value.quantize(step, rounding=ROUND_HALF_UP))


def _pct(part: int | Decimal, whole: int | Decimal) -> Decimal | None:
    if not whole:
        return None
    return Decimal(part) * 100 / Decimal(whole)


def _opt(value: Decimal | None, step: Decimal = _PCT) -> str | None:
    return None if value is None else _round(value, step)


def _mean(values: list[Decimal]) -> Decimal | None:
    return sum(values, Decimal(0)) / len(values) if values else None


def _std(values: list[Decimal]) -> Decimal | None:
    """Sample standard deviation (n - 1); 0 for a single value; None for no values."""
    if not values:
        return None
    if len(values) == 1:
        return Decimal(0)
    mean = sum(values, Decimal(0)) / len(values)
    variance = sum(((v - mean) ** 2 for v in values), Decimal(0)) / (len(values) - 1)
    return variance.sqrt()


def percentile(values: list[Decimal], p: int) -> Decimal | None:
    """Nearest-rank percentile: the value at rank ceil(p * n / 100) of the sorted list."""
    if not values:
        return None
    ordered = sorted(values)
    rank = -(-p * len(ordered) // 100)
    return ordered[max(rank, 1) - 1]


class GroupSummary(BaseModel):
    """Metrics of one (model, mode) group. Keys match web/src/pages/evals/types.ts."""

    model: str
    mode: str
    questions: int
    traces: int
    numeric_accuracy_pct: str | None
    all_keys_correct_pct: str | None
    accuracy_by_category: dict[str, str]
    accuracy_by_repeat_mean: str | None
    accuracy_by_repeat_std: str | None
    figures_total: int
    invented_figures: int
    invented_rate_pct: str | None
    refusals_ok_pct: str | None
    tool_selection_pct: str | None
    avg_tool_calls: str | None
    judge_mean: str | None
    judge_std: str | None
    avg_input_tokens: int
    avg_output_tokens: int
    cost_per_question_usd: str
    estimated_cost_per_question_usd: str
    latency_p50_s: str | None
    latency_p95_s: str | None
    errors: int


def _key_accuracy(scored: list[ScoredTrace]) -> Decimal | None:
    applicable = [s.numeric for s in scored if s.numeric.applicable]
    return _pct(sum(n.correct for n in applicable), sum(n.total for n in applicable))


def _avg_int(values: list[int]) -> int:
    return int((Decimal(sum(values)) / len(values)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def summarize_group(model: str, mode: str, scored: list[ScoredTrace]) -> GroupSummary:
    traces = [s.trace for s in scored]
    n = len(traces)
    applicable = [s for s in scored if s.numeric.applicable]
    by_category: dict[str, str] = {}
    for category in sorted({s.category for s in applicable}):
        value = _key_accuracy([s for s in applicable if s.category == category])
        if value is not None:
            by_category[category] = _round(value, _PCT)
    repeats = [
        value
        for repeat in sorted({s.trace.repeat for s in applicable})
        if (value := _key_accuracy([s for s in applicable if s.trace.repeat == repeat])) is not None
    ]
    figures = sum(s.provenance.figures for s in scored)
    invented = sum(len(s.provenance.ungrounded) for s in scored)
    refusals = [s for s in scored if s.category == "refusal"]
    refusals_ok = [s for s in refusals if s.trace.error is None and not s.provenance.ungrounded]
    selections = [
        s.tool_selection
        for s in scored
        if s.tool_selection is not None and s.tool_selection.expected
    ]
    tools_mode = mode == "tools"
    judged = [Decimal(s.judge.verdict.score) for s in scored if s.judge is not None]
    real_cost = sum((Decimal(t.cost_usd) for t in traces), Decimal(0))
    estimated = sum((Decimal(t.estimated_cost_usd) for t in traces), Decimal(0))
    latencies = [Decimal(str(t.latency_s)) for t in traces]
    return GroupSummary(
        model=model,
        mode=mode,
        questions=len({t.question_id for t in traces}),
        traces=n,
        numeric_accuracy_pct=_opt(_key_accuracy(applicable)),
        all_keys_correct_pct=_opt(
            _pct(sum(1 for s in applicable if s.numeric.all_correct), len(applicable))
        ),
        accuracy_by_category=by_category,
        accuracy_by_repeat_mean=_opt(_mean(repeats)),
        accuracy_by_repeat_std=_opt(_std(repeats)),
        figures_total=figures,
        invented_figures=invented,
        invented_rate_pct=_opt(_pct(invented, figures)),
        refusals_ok_pct=_opt(_pct(len(refusals_ok), len(refusals))),
        tool_selection_pct=_opt(
            _pct(sum(1 for s in selections if s.all_expected_called), len(selections))
            if tools_mode
            else None
        ),
        avg_tool_calls=_opt(_mean([Decimal(len(t.tool_calls)) for t in traces]))
        if tools_mode
        else None,
        judge_mean=_opt(_mean(judged)),
        judge_std=_opt(_std(judged)),
        avg_input_tokens=_avg_int([t.input_tokens for t in traces]),
        avg_output_tokens=_avg_int([t.output_tokens for t in traces]),
        cost_per_question_usd=_round(real_cost / n, _USD),
        estimated_cost_per_question_usd=_round(estimated / n, _USD),
        latency_p50_s=_opt(percentile(latencies, 50), _SEC),
        latency_p95_s=_opt(percentile(latencies, 95), _SEC),
        errors=sum(1 for t in traces if t.error is not None),
    )
