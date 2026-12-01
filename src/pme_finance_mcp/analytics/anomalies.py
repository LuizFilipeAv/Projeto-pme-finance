"""Anomaly detection for expenses, revenue concentration, margins, runway and receivables."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from pme_finance_mcp.analytics.cashflow import cash_flow
from pme_finance_mcp.analytics.clients import margin_by_client
from pme_finance_mcp.analytics.common import available_months, require_range
from pme_finance_mcp.analytics.expenses import monthly_category_totals
from pme_finance_mcp.models import AnalyticsResult, Money, money
from pme_finance_mcp.periods import add_months, last_day

AnomalyType = Literal[
    "expense_spike",
    "duplicate_expense",
    "revenue_concentration",
    "negative_margin_client",
    "low_runway",
    "overdue_concentration",
]
Severity = Literal["high", "medium", "low"]
SensitivityLevel = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class SensitivityParams:
    """Thresholds of the expense spike rule for one sensitivity level."""

    k: Decimal
    min_increase_pct: Decimal


SENSITIVITY: dict[SensitivityLevel, SensitivityParams] = {
    "low": SensitivityParams(k=Decimal("3"), min_increase_pct=Decimal("1.00")),
    "medium": SensitivityParams(k=Decimal("2"), min_increase_pct=Decimal("0.75")),
    "high": SensitivityParams(k=Decimal("1.5"), min_increase_pct=Decimal("0.50")),
}

SPIKE_HISTORY_MONTHS = 6
SPIKE_MIN_HISTORY = 3
SPIKE_MIN_INCREASE_CENTS = Decimal("50000")
SPIKE_HIGH_RATIO = Decimal("2")
SPIKE_MEDIUM_RATIO = Decimal("1")

DUPLICATE_WINDOW_DAYS = 3

CONCENTRATION_MEDIUM_PCT = Decimal("30")
CONCENTRATION_HIGH_PCT = Decimal("40")
NEGATIVE_MARGIN_HIGH_PCT = Decimal("-20")
MARGIN_CLIENTS_TOP_N = 50

RUNWAY_THRESHOLD_MONTHS = Decimal("1")
RUNWAY_HIGH_MONTHS = Decimal("0.5")

OVERDUE_DAYS = 30
OVERDUE_HIGH_DAYS = 60
OVERDUE_MIN_INVOICES = 2

_SEVERITY_RANK: dict[Severity, int] = {"high": 0, "medium": 1, "low": 2}
_ONE = Decimal("1")


class Anomaly(BaseModel):
    model_config = ConfigDict(frozen=True)

    type: AnomalyType = Field(description="Rule that raised the anomaly.")
    severity: Severity = Field(description="How urgent the anomaly is: high, medium or low.")
    month: str | None = Field(description="Month (YYYY-MM) the anomaly refers to, if any.")
    client_id: str | None = Field(description="Client the anomaly refers to, if any.")
    category: str | None = Field(description="Expense category the anomaly refers to, if any.")
    impact: Money = Field(description="Estimated financial impact of the anomaly.")
    description: str = Field(description="One-line human-readable explanation.")
    evidence: dict[str, str | int] = Field(description="The numbers that justify the anomaly.")


class Anomalies(AnalyticsResult):
    model_config = ConfigDict(frozen=True)

    start: str
    end: str
    sensitivity: SensitivityLevel
    anomalies: list[Anomaly]
    counts_by_type: dict[str, int]


def _round_cents(value: Decimal) -> int:
    return int(value.quantize(_ONE, rounding=ROUND_HALF_EVEN))


def _spike_severity(increase: Decimal, mean: Decimal) -> Severity:
    if mean == 0:
        return "high"
    ratio = increase / mean
    if ratio >= SPIKE_HIGH_RATIO:
        return "high"
    if ratio >= SPIKE_MEDIUM_RATIO:
        return "medium"
    return "low"


def _expense_spikes(
    conn: duckdb.DuckDBPyConnection, months: list[str], params: SensitivityParams
) -> list[Anomaly]:
    found: list[Anomaly] = []
    totals = monthly_category_totals(conn)
    available = set(available_months(conn))
    for category, month_map in totals.items():
        for month in months:
            history = [
                month_map.get(past, 0)
                for past in (add_months(month, -o) for o in range(1, SPIKE_HISTORY_MONTHS + 1))
                if past in available
            ]
            if len(history) < SPIKE_MIN_HISTORY:
                continue
            n = Decimal(len(history))
            mean = Decimal(sum(history)) / n
            std = (sum((Decimal(v) - mean) ** 2 for v in history) / n).sqrt()
            month_total = month_map.get(month, 0)
            increase = Decimal(month_total) - mean
            if increase <= 0:
                continue
            beats_std = increase > 0 if std == 0 else increase > params.k * std
            beats_pct = increase > 0 if mean == 0 else increase >= params.min_increase_pct * mean
            if not (beats_std and beats_pct and increase >= SPIKE_MIN_INCREASE_CENTS):
                continue
            impact_cents = _round_cents(increase)
            mean_cents = _round_cents(mean)
            found.append(
                Anomaly(
                    type="expense_spike",
                    severity=_spike_severity(increase, mean),
                    month=month,
                    client_id=None,
                    category=category,
                    impact=money(impact_cents),
                    description=(
                        f"Expense spike in {category} for {month}: "
                        f"{money(month_total).brl} is {money(impact_cents).brl} "
                        f"above mean {money(mean_cents).brl}."
                    ),
                    evidence={
                        "month_total_cents": month_total,
                        "mean_6m_cents": mean_cents,
                        "std_6m_cents": _round_cents(std),
                        "history_months": len(history),
                    },
                )
            )
    return found


def _duplicate_expenses(conn: duckdb.DuckDBPyConnection, start: str, end: str) -> list[Anomaly]:
    rows = conn.execute(
        """
        SELECT expense_id, date, category, vendor, amount_cents
        FROM expenses
        WHERE category NOT IN ('taxes', 'profit_distribution')
        ORDER BY vendor, amount_cents, date
        """
    ).fetchall()
    found: list[Anomaly] = []
    for i, (id1, date1, _cat1, vendor1, amount1) in enumerate(rows):
        for id2, date2, _cat2, vendor2, amount2 in rows[i + 1 :]:
            if str(vendor1) != str(vendor2):
                break
            if int(amount1) != int(amount2) or abs((date2 - date1).days) > DUPLICATE_WINDOW_DAYS:
                continue
            month1 = date1.strftime("%Y-%m")
            month2 = date2.strftime("%Y-%m")
            if not (start <= month1 <= end or start <= month2 <= end):
                continue
            cents = int(amount1)
            found.append(
                Anomaly(
                    type="duplicate_expense",
                    severity="medium",
                    month=month2,
                    client_id=None,
                    category=None,
                    impact=money(cents),
                    description=(
                        f"Possible duplicate expense: {vendor1} "
                        f"{money(cents).brl} on {date1} and {date2}."
                    ),
                    evidence={
                        "expense_ids": f"{id1},{id2}",
                        "vendor": str(vendor1),
                        "amount_cents": cents,
                        "date1": str(date1),
                        "date2": str(date2),
                    },
                )
            )
    return found


def _client_anomalies(conn: duckdb.DuckDBPyConnection, start: str, end: str) -> list[Anomaly]:
    found: list[Anomaly] = []
    report = margin_by_client(conn, start, end, top_n=MARGIN_CLIENTS_TOP_N)
    for c in report.clients:
        share = c.revenue_share_pct
        if share is None or share <= CONCENTRATION_MEDIUM_PCT:
            continue
        found.append(
            Anomaly(
                type="revenue_concentration",
                severity="high" if share > CONCENTRATION_HIGH_PCT else "medium",
                month=None,
                client_id=c.client_id,
                category=None,
                impact=c.revenue,
                description=(
                    f"Revenue concentration: {c.name} ({c.client_id}) has "
                    f"{share:.2f}% of revenue ({money(c.revenue.cents).brl})."
                ),
                evidence={"revenue_share_pct": str(share), "revenue_cents": c.revenue.cents},
            )
        )
    for c in report.negative_margin_clients:
        pct = c.margin_pct
        found.append(
            Anomaly(
                type="negative_margin_client",
                severity="high" if pct is not None and pct < NEGATIVE_MARGIN_HIGH_PCT else "medium",
                month=None,
                client_id=c.client_id,
                category=None,
                impact=money(-c.margin.cents),
                description=(
                    f"Negative margin client: {c.name} ({c.client_id}) margin "
                    f"{money(c.margin.cents).brl} ({pct if pct is not None else 'n/a'}%)."
                ),
                evidence={
                    "margin_cents": c.margin.cents,
                    "margin_pct": str(pct) if pct is not None else "n/a",
                },
            )
        )
    return found


def _low_runway(conn: duckdb.DuckDBPyConnection, start: str, end: str) -> list[Anomaly]:
    found: list[Anomaly] = []
    for row in cash_flow(conn, start, end).months:
        runway = row.runway_months
        if runway is None or runway >= RUNWAY_THRESHOLD_MONTHS:
            continue
        closing = row.closing_balance.cents
        fixed_avg = row.fixed_cost_avg_3m.cents
        found.append(
            Anomaly(
                type="low_runway",
                severity="high" if runway < RUNWAY_HIGH_MONTHS else "medium",
                month=row.month,
                client_id=None,
                category=None,
                impact=money(max(fixed_avg - closing, 0)),
                description=(
                    f"Low runway in {row.month}: {runway:.2f} months "
                    f"(closing {money(closing).brl}, avg fixed {money(fixed_avg).brl})."
                ),
                evidence={
                    "runway_months": str(runway),
                    "closing_balance_cents": closing,
                    "fixed_cost_avg_3m_cents": fixed_avg,
                },
            )
        )
    return found


def _overdue_concentration(conn: duckdb.DuckDBPyConnection, end: str) -> list[Anomaly]:
    as_of = last_day(end)
    rows = conn.execute(
        """
        SELECT invoice_id, client_id, amount_cents, due_date
        FROM invoices
        WHERE issue_date <= ? AND (paid_date IS NULL OR paid_date > ?)
        """,
        [as_of, as_of],
    ).fetchall()
    overdue: dict[str, list[tuple[int, int]]] = defaultdict(list)  # client -> (days, cents)
    for _inv_id, client_id, amount, due_date in rows:
        days = (as_of - due_date).days
        if days > OVERDUE_DAYS:
            overdue[str(client_id)].append((days, int(amount)))

    client_rows = conn.execute("SELECT client_id, name FROM clients").fetchall()
    names = {str(cid): str(name) for cid, name in client_rows}
    found: list[Anomaly] = []
    for client_id, invoices in overdue.items():
        if len(invoices) < OVERDUE_MIN_INVOICES:
            continue
        total = sum(cents for _, cents in invoices)
        max_days = max(days for days, _ in invoices)
        found.append(
            Anomaly(
                type="overdue_concentration",
                severity="high" if max_days > OVERDUE_HIGH_DAYS else "medium",
                month=None,
                client_id=client_id,
                category=None,
                impact=money(total),
                description=(
                    f"Overdue concentration: {names.get(client_id, client_id)} ({client_id}) has "
                    f"{len(invoices)} invoices > {OVERDUE_DAYS} days overdue "
                    f"(total {money(total).brl})."
                ),
                evidence={
                    "overdue_invoices_count_gt30": len(invoices),
                    "total_overdue_cents": total,
                    "max_days_overdue": max_days,
                },
            )
        )
    return found


def detect_anomalies(
    conn: duckdb.DuckDBPyConnection,
    start: str,
    end: str,
    sensitivity: SensitivityLevel = "medium",
) -> Anomalies:
    months = require_range(conn, start, end)
    anomalies = [
        *_expense_spikes(conn, months, SENSITIVITY[sensitivity]),
        *_duplicate_expenses(conn, start, end),
        *_client_anomalies(conn, start, end),
        *_low_runway(conn, start, end),
        *_overdue_concentration(conn, end),
    ]
    anomalies.sort(
        key=lambda a: (
            _SEVERITY_RANK[a.severity],
            -a.impact.cents,
            a.type,
            a.month or "",
            a.client_id or "",
        )
    )
    counts: dict[str, int] = defaultdict(int)
    for a in anomalies:
        counts[a.type] += 1
    return Anomalies(
        start=start,
        end=end,
        sensitivity=sensitivity,
        anomalies=anomalies,
        counts_by_type=dict(counts),
    )
