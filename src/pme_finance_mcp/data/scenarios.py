"""Ground truth of the planted scenarios A1-A7 and the generator's self-validation.

The facts are recomputed from the raw generated rows with plain Python, independently of
`analytics/`, so scenario tests cross-check the analytics layer against a second implementation.
Only the Simples rules (`tax/`) are shared, because they are the legal definition.
"""

from __future__ import annotations

import itertools
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from pme_finance_mcp.data.generator import Dataset
from pme_finance_mcp.periods import add_months, month_of
from pme_finance_mcp.tax.simples import Annex, annex_for, monthly_tax

NON_OPERATING = frozenset({"taxes", "profit_distribution"})
CONCENTRATION_LIMIT = Fraction(30, 100)
DUPLICATE_WINDOW_DAYS = 3

A1_CLIENT, A4_CLIENT, A5_CLIENT = "C07", "C11", "C01"
A2_MONTH, A2_CATEGORY, A2_VENDOR = "2026-05", "software", "VectorPro Licenses"
A3_RAISE_MONTH = "2026-03"
A4_MONTHS = ("2026-09", "2026-10", "2026-11")
A6_MONTH = "2026-02"
A7_VENDOR, A7_DATES = "Contábil Alfa", (date(2025, 9, 10), date(2025, 9, 12))


class ScenarioValidationError(RuntimeError):
    """The generated data does not reproduce a planted scenario as designed."""


@dataclass(frozen=True)
class _Ledger:
    months: list[str]
    revenue: dict[str, int]
    payroll: dict[str, int]
    payroll_cost: dict[str, int]
    fixed_cost: dict[str, int]
    balance: dict[str, int]


def _pct(value: Fraction) -> str:
    return str((Decimal(value.numerator) * 100 / value.denominator).quantize(Decimal("0.01")))


def _round(value: Fraction) -> int:
    exact = Decimal(value.numerator) / Decimal(value.denominator)
    return int(exact.quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def _ledger(ds: Dataset) -> _Ledger:
    months = [month_of(row.date) for row in ds.bank_balance]
    revenue: dict[str, int] = defaultdict(int)
    for inv in ds.invoices:
        revenue[month_of(inv.issue_date)] += inv.amount_cents
    payroll: dict[str, int] = defaultdict(int)
    for row in ds.payroll:
        payroll[row.month] += (
            row.gross_salary_cents + row.employer_charges_cents + row.pro_labore_cents
        )
    payroll_cost = dict(payroll)
    for prior in ds.prior_history:
        revenue[prior.month] += prior.gross_revenue_cents
        payroll[prior.month] += prior.payroll_cents
    fixed = {month: payroll_cost.get(month, 0) for month in months}
    for exp in ds.expenses:
        if exp.is_recurring:
            fixed[month_of(exp.date)] += exp.amount_cents
    balance = {month_of(row.date): row.balance_cents for row in ds.bank_balance}
    return _Ledger(months, dict(revenue), dict(payroll), payroll_cost, fixed, balance)


def _client_margins(ds: Dataset) -> dict[str, tuple[int, int]]:
    """client_id -> (revenue, allocated cost) over the whole period."""
    revenue: dict[str, int] = defaultdict(int)
    for inv in ds.invoices:
        revenue[inv.client_id] += inv.amount_cents
    cost: dict[str, Fraction] = defaultdict(Fraction)
    for row in ds.payroll:
        if row.monthly_hours == 0:
            continue
        rate = Fraction(row.gross_salary_cents + row.employer_charges_cents, row.monthly_hours)
        for client_id, hours in row.allocated_hours_by_client.items():
            cost[client_id] += rate * hours
    for exp in ds.expenses:
        if exp.allocated_client_id and exp.category not in NON_OPERATING:
            cost[exp.allocated_client_id] += exp.amount_cents
    clients = set(revenue) | set(cost)
    return {c: (revenue.get(c, 0), round(cost.get(c, Fraction(0)))) for c in sorted(clients)}


def _annex_timeline(ledger: _Ledger) -> list[dict[str, Any]]:
    timeline = []
    for month in ledger.months:
        window = [add_months(month, -offset) for offset in range(1, 13)]
        rbt12 = sum(ledger.revenue.get(m, 0) for m in window)
        payroll12 = sum(ledger.payroll.get(m, 0) for m in window)
        timeline.append(
            {
                "month": month,
                "rbt12": rbt12,
                "payroll12": payroll12,
                "annex": annex_for(payroll12, rbt12),
            }
        )
    return timeline


def _runway(ledger: _Ledger, month: str) -> tuple[int, Decimal]:
    index = ledger.months.index(month)
    window = ledger.months[max(0, index - 2) : index + 1]
    mean = Decimal(sum(ledger.fixed_cost[m] for m in window)) / len(window)
    mean_cents = int(mean.quantize(Decimal(1), rounding=ROUND_HALF_EVEN))
    return mean_cents, Decimal(ledger.balance[month]) / mean_cents


def _duplicate_pairs(ds: Dataset) -> list[tuple[str, str]]:
    candidates = [e for e in ds.expenses if e.category not in NON_OPERATING]
    by_key: dict[tuple[str, int], list[Any]] = defaultdict(list)
    for exp in candidates:
        by_key[(exp.vendor, exp.amount_cents)].append(exp)
    pairs = []
    for rows in by_key.values():
        rows.sort(key=lambda e: (e.date, e.expense_id))
        for i, first in enumerate(rows):
            for second in rows[i + 1 :]:
                if (second.date - first.date).days <= DUPLICATE_WINDOW_DAYS:
                    pairs.append((first.expense_id, second.expense_id))
    return sorted(pairs)


def build_ground_truth(ds: Dataset) -> dict[str, Any]:
    """Facts each planted scenario must surface. Scenarios outside the period are omitted."""
    ledger = _ledger(ds)
    months = set(ledger.months)
    period_end = ds.bank_balance[-1].date
    truth: dict[str, Any] = {}

    margins = _client_margins(ds)
    rev, cost = margins.get(A1_CLIENT, (0, 0))
    if rev - cost < 0:
        truth["A1"] = {
            "description": "Client with negative margin (over-serviced, low fee).",
            "client_id": A1_CLIENT,
            "revenue_cents": rev,
            "allocated_cost_cents": cost,
            "margin_cents": rev - cost,
            "expected_tool": "get_margin_by_client",
        }

    if A2_MONTH in months:
        software: dict[str, int] = defaultdict(int)
        for exp in ds.expenses:
            if exp.category == A2_CATEGORY:
                software[month_of(exp.date)] += exp.amount_cents
        history = [software.get(add_months(A2_MONTH, -k), 0) for k in range(1, 7)]
        mean = Fraction(sum(history), len(history))
        total = software[A2_MONTH]
        truth["A2"] = {
            "description": "Software expense spike from a one-off annual license.",
            "category": A2_CATEGORY,
            "month": A2_MONTH,
            "vendor": A2_VENDOR,
            "month_total_cents": total,
            "mean_6m_cents": _round(mean),
            "increase_pct": _pct((total - mean) / mean),
            "expected_tool": "detect_anomalies",
        }

    timeline = _annex_timeline(ledger)
    changes = [
        (prev, cur) for prev, cur in itertools.pairwise(timeline) if prev["annex"] != cur["annex"]
    ]
    if A3_RAISE_MONTH in months and changes:
        prev, cur = changes[0]
        other: Annex = "V" if cur["annex"] == "III" else "III"
        revenue = ledger.revenue.get(cur["month"], 0)
        tax = monthly_tax(revenue, cur["rbt12"], cur["annex"])
        tax_other = monthly_tax(revenue, cur["rbt12"], other)
        truth["A3"] = {
            "description": "Pro-labore raise pushes the Fator R over 28%: Anexo V -> III.",
            "raise_month": A3_RAISE_MONTH,
            "month": cur["month"],
            "from_annex": prev["annex"],
            "to_annex": cur["annex"],
            "fator_r_before_pct": _pct(Fraction(prev["payroll12"], prev["rbt12"])),
            "fator_r_after_pct": _pct(Fraction(cur["payroll12"], cur["rbt12"])),
            "revenue_cents": revenue,
            "tax_cents": tax,
            "tax_other_annex_cents": tax_other,
            "tax_delta_cents": tax - tax_other,
            "expected_tool": "compute_fator_r",
        }

    a4 = [
        inv
        for inv in ds.invoices
        if inv.client_id == A4_CLIENT and month_of(inv.issue_date) in A4_MONTHS
    ]
    if len(a4) > 0 and A4_MONTHS[-1] in months:
        truth["A4"] = {
            "description": (
                "Client stopped paying: invoices of three months unpaid, "
                "several more than 60 days late."
            ),
            "client_id": A4_CLIENT,
            "as_of": period_end.isoformat(),
            "invoice_ids": sorted(inv.invoice_id for inv in a4),
            "days_overdue": sorted(((period_end - inv.due_date).days for inv in a4), reverse=True),
            "total_overdue_cents": sum(inv.amount_cents for inv in a4),
            "expected_tool": "get_receivables_aging",
        }

    total_revenue = sum(rev for rev, _ in margins.values())
    share = Fraction(margins.get(A5_CLIENT, (0, 0))[0], total_revenue or 1)
    if share > CONCENTRATION_LIMIT:
        truth["A5"] = {
            "description": "Revenue concentration: one client above 30% of revenue.",
            "client_id": A5_CLIENT,
            "revenue_cents": margins[A5_CLIENT][0],
            "total_revenue_cents": total_revenue,
            "share_pct": _pct(share),
            "expected_tool": "get_margin_by_client",
        }

    if A6_MONTH in months:
        mean_cents, runway = _runway(ledger, A6_MONTH)
        truth["A6"] = {
            "description": "Cash below one month of fixed cost after an equipment purchase.",
            "month": A6_MONTH,
            "closing_balance_cents": ledger.balance[A6_MONTH],
            "fixed_cost_avg_3m_cents": mean_cents,
            "runway_months": str(runway.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)),
            "expected_tool": "get_cash_flow",
        }

    a7 = [e for e in ds.expenses if e.vendor == A7_VENDOR and e.date in A7_DATES]
    if len(a7) == 2:
        truth["A7"] = {
            "description": "Duplicate payment: same vendor and amount two days apart.",
            "vendor": A7_VENDOR,
            "amount_cents": a7[0].amount_cents,
            "expense_ids": sorted(e.expense_id for e in a7),
            "dates": [d.isoformat() for d in A7_DATES],
            "expected_tool": "detect_anomalies",
        }
    return truth


def _balance_errors(ds: Dataset, ledger: _Ledger) -> list[str]:
    previous = ds.metadata["opening_balance_cents"]
    if not isinstance(previous, int):
        return ["metadata has no integer opening_balance_cents"]
    paid: dict[str, int] = defaultdict(int)
    for inv in ds.invoices:
        if inv.paid_date is not None:
            paid[month_of(inv.paid_date)] += inv.paid_amount_cents
    spent: dict[str, int] = defaultdict(int)
    for exp in ds.expenses:
        spent[month_of(exp.date)] += exp.amount_cents
    errors = []
    for month in ledger.months:
        expected = previous + paid[month] - spent[month] - ledger.payroll_cost[month]
        if expected != ledger.balance[month]:
            errors.append(f"balance identity broken in {month}")
        previous = ledger.balance[month]
    return errors


def _scenario_errors(ds: Dataset, ledger: _Ledger, truth: dict[str, Any]) -> list[str]:
    errors = []
    margins = _client_margins(ds)
    negative = [c for c, (rev, cost) in margins.items() if rev - cost < 0]
    if negative != [A1_CLIENT]:
        errors.append(f"A1: expected only {A1_CLIENT} with negative margin, got {negative}")
    timeline = _annex_timeline(ledger)
    switches = [cur for prev, cur in itertools.pairwise(timeline) if prev["annex"] != cur["annex"]]
    if len(switches) != 1 or switches[0]["month"] <= A3_RAISE_MONTH:
        errors.append(f"A3: expected one annex switch after the raise, got {switches}")
    total = sum(rev for rev, _ in margins.values())
    above = [c for c, (rev, _) in margins.items() if Fraction(rev, total) > CONCENTRATION_LIMIT]
    if above != [A5_CLIENT]:
        errors.append(f"A5: expected only {A5_CLIENT} above 30% of revenue, got {above}")
    low = [m for m in ledger.months if _runway(ledger, m)[1] < 1]
    if low != [A6_MONTH]:
        errors.append(f"A6: runway < 1 expected only in {A6_MONTH}, got {low}")
    if "A7" not in truth or _duplicate_pairs(ds) != [tuple(truth["A7"]["expense_ids"])]:
        errors.append(f"A7: unexpected duplicate pairs {_duplicate_pairs(ds)}")
    missing = sorted({"A1", "A2", "A3", "A4", "A5", "A6", "A7"} - set(truth))
    if missing:
        errors.append(f"scenarios missing from the ground truth: {missing}")
    return errors


def validate(ds: Dataset, truth: dict[str, Any], *, scenarios: bool = True) -> None:
    """Raise ScenarioValidationError if the data breaks an invariant of docs/data-model.md §5.

    The balance identity is always checked. The scenario invariants are designed for the default
    period (24 months from 2025-01); pass `scenarios=False` for other periods.
    """
    ledger = _ledger(ds)
    errors = _balance_errors(ds, ledger)
    if scenarios:
        errors += _scenario_errors(ds, ledger, truth)
    if errors:
        raise ScenarioValidationError("; ".join(errors))


def write_ground_truth(truth: dict[str, Any], out_dir: Path) -> None:
    payload = json.dumps(truth, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    (out_dir / "ground_truth.json").write_text(payload, encoding="utf-8", newline="\n")
