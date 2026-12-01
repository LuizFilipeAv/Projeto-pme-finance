"""Score traces with the deterministic checks (and optionally the judge).

Grounding sources differ by mode:
- tools: only numbers returned by the tools of that conversation. Anything else is invented.
- baseline: the model saw the raw data, so a figure counts as grounded when it is a raw value of
  the dataset or one of the question's correct answers. A wrong computed number is invented.
  This is deliberately generous to the baseline.
"""

from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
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
