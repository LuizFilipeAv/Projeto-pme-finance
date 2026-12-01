"""Anomaly detection for expenses, revenue concentration, margins, runway and receivables."""

from __future__ import annotations

from collections import defaultdict
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Literal

import duckdb
from pydantic import BaseModel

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


class Anomaly(BaseModel):
    type: AnomalyType
    severity: Severity
    month: str | None
    client_id: str | None
    category: str | None
    impact: Money
    description: str
    evidence: dict[str, str | int]


class Anomalies(AnalyticsResult):
    start: str
    end: str
    sensitivity: Literal["low", "medium", "high"]
    anomalies: list[Anomaly]
    counts_by_type: dict[str, int]


def _severity_rank(sev: Severity) -> int:
    return {"high": 0, "medium": 1, "low": 2}[sev]


def _format_brl_cents(cents: int) -> str:
    # simple BRL format like R$ 1.000,00 using money().brl
    return money(cents).brl


def detect_anomalies(  # noqa: PLR0912, PLR0915
    conn: duckdb.DuckDBPyConnection,
    start: str,
    end: str,
    sensitivity: Literal["low", "medium", "high"] = "medium",
) -> Anomalies:
    months = require_range(conn, start, end)
    anomalies: list[Anomaly] = []

    # params
    if sensitivity == "low":
        k = Decimal("3")
        min_increase_pct = Decimal("1.00")  # 100%
    elif sensitivity == "medium":
        k = Decimal("2")
        min_increase_pct = Decimal("0.75")  # 75% (fraction)
    else:  # high
        k = Decimal("1.5")
        min_increase_pct = Decimal("0.50")  # 50%

    # 1) expense_spike
    cat_months = monthly_category_totals(conn)
    avail = set(available_months(conn))
    for category, month_map in cat_months.items():
        for m in months:
            history_vals: list[int] = []
            for offset in range(1, 7):
                hm = add_months(m, -offset)
                if hm in avail:
                    history_vals.append(month_map.get(hm, 0))
            if len(history_vals) < 3:
                continue
            n = Decimal(len(history_vals))
            mean_dec = Decimal(sum(history_vals)) / n
            var_sum = Decimal("0")
            for v in history_vals:
                diff = Decimal(v) - mean_dec
                var_sum += diff * diff
            pop_var = var_sum / n
            pop_std = pop_var.sqrt() if pop_var >= 0 else Decimal("0")
            total_m = month_map.get(m, 0)
            increase = Decimal(total_m) - mean_dec
            if increase <= 0:
                continue
            cond_std = increase > 0 if pop_std == 0 else increase > (k * pop_std)
            cond_pct = increase > 0 if mean_dec == 0 else increase >= (min_increase_pct * mean_dec)
            cond_abs = increase >= Decimal("50000")
            if cond_std and cond_pct and cond_abs:
                impact_cents = int(increase.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
                if mean_dec == 0:
                    severity: Severity = "high"
                else:
                    ratio = increase / mean_dec
                    if ratio >= Decimal("2"):
                        severity = "high"
                    elif ratio >= Decimal("1"):
                        severity = "medium"
                    else:
                        severity = "low"
                mean_c = int(mean_dec.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
                desc = (
                    f"Expense spike in {category} for {m}: "
                    f"{_format_brl_cents(total_m)} is {_format_brl_cents(impact_cents)} "
                    f"above mean {_format_brl_cents(mean_c)}."
                )
                anomalies.append(
                    Anomaly(
                        type="expense_spike",
                        severity=severity,
                        month=m,
                        client_id=None,
                        category=category,
                        impact=money(impact_cents),
                        description=desc,
                        evidence={
                            "month_total_cents": total_m,
                            "mean_6m_cents": mean_c,
                            "std_6m_cents": int(
                                pop_std.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN)
                            ),
                            "history_months": len(history_vals),
                        },
                    )
                )

    # 2) duplicate_expense (same vendor+amount, |date diff|<=3, one in range)
    rows = conn.execute(
        """
        SELECT expense_id, date, category, vendor, amount_cents
        FROM expenses
        WHERE category NOT IN ('taxes','profit_distribution')
        ORDER BY vendor, amount_cents, date
        """,
    ).fetchall()
    nrows = len(rows)
    for i in range(nrows):
        eid1, d1, _cat1, v1, a1 = rows[i]
        for j in range(i + 1, nrows):
            eid2, d2, _cat2, v2, a2 = rows[j]
            if str(v1) != str(v2):
                break
            if int(a1) != int(a2):
                continue
            if abs((d2 - d1).days) > 3:
                continue
            m1 = d1.strftime("%Y-%m") if hasattr(d1, "strftime") else str(d1)[:7]
            m2 = d2.strftime("%Y-%m") if hasattr(d2, "strftime") else str(d2)[:7]
            if (m1 >= start and m1 <= end) or (m2 >= start and m2 <= end):
                impact_cents = int(a1)
                desc = (
                    f"Possible duplicate expense: {v1} "
                    f"{_format_brl_cents(impact_cents)} on {d1} and {d2}."
                )
                anomalies.append(
                    Anomaly(
                        type="duplicate_expense",
                        severity="medium",
                        month=m2,
                        client_id=None,
                        category=None,
                        impact=money(impact_cents),
                        description=desc,
                        evidence={
                            "expense_ids": f"{eid1},{eid2}",
                            "vendor": str(v1),
                            "amount_cents": int(a1),
                            "date1": str(d1),
                            "date2": str(d2),
                        },
                    )
                )
    # 3) revenue_concentration, 4) negative_margin_client via margin_by_client
    mbc = margin_by_client(conn, start, end, top_n=50)
    for c in mbc.clients:
        # revenue_concentration: clients with revenue_share_pct > 30
        if c.revenue_share_pct is not None and c.revenue_share_pct > Decimal("30"):
            sev: Severity = "high" if c.revenue_share_pct > Decimal("40") else "medium"
            desc = (
                f"Revenue concentration: {c.name} ({c.client_id}) has "
                f"{c.revenue_share_pct:.2f}% of revenue "
                f"({_format_brl_cents(c.revenue.cents)})."
            )
            anomalies.append(
                Anomaly(
                    type="revenue_concentration",
                    severity=sev,
                    month=None,
                    client_id=c.client_id,
                    category=None,
                    impact=c.revenue,
                    description=desc,
                    evidence={
                        "revenue_share_pct": str(c.revenue_share_pct),
                        "revenue_cents": c.revenue.cents,
                    },
                )
            )
    for c in mbc.negative_margin_clients:
        # impact = -margin (positive cents lost)
        impact_cents = -c.margin.cents
        sev2: Severity = (
            "high" if (c.margin_pct is not None and c.margin_pct < Decimal("-20")) else "medium"
        )
        desc = (
            f"Negative margin client: {c.name} ({c.client_id}) margin "
            f"{_format_brl_cents(c.margin.cents)} "
            f"({c.margin_pct if c.margin_pct is not None else 'n/a'}%)."
        )
        anomalies.append(
            Anomaly(
                type="negative_margin_client",
                severity=sev2,
                month=None,
                client_id=c.client_id,
                category=None,
                impact=money(impact_cents),
                description=desc,
                evidence={
                    "margin_cents": c.margin.cents,
                    "margin_pct": str(c.margin_pct) if c.margin_pct is not None else "n/a",
                },
            )
        )

    # 5) low_runway from cash_flow
    cf = cash_flow(conn, start, end)
    for mrow in cf.months:
        if mrow.runway_months is not None and mrow.runway_months < Decimal("1"):
            sev3: Severity = "high" if mrow.runway_months < Decimal("0.5") else "medium"
            # impact = fixed_cost_avg_3m - closing_balance (shortfall to 1 month)
            impact_cents = mrow.fixed_cost_avg_3m.cents - mrow.closing_balance.cents
            impact_cents = max(impact_cents, 0)
            desc = (
                f"Low runway in {mrow.month}: {mrow.runway_months:.2f} months "
                f"(closing {_format_brl_cents(mrow.closing_balance.cents)}, "
                f"avg fixed {_format_brl_cents(mrow.fixed_cost_avg_3m.cents)})."
            )
            anomalies.append(
                Anomaly(
                    type="low_runway",
                    severity=sev3,
                    month=mrow.month,
                    client_id=None,
                    category=None,
                    impact=money(impact_cents),
                    description=desc,
                    evidence={
                        "runway_months": str(mrow.runway_months),
                        "closing_balance_cents": mrow.closing_balance.cents,
                        "fixed_cost_avg_3m_cents": mrow.fixed_cost_avg_3m.cents,
                    },
                )
            )

    # 6) overdue_concentration: >=2 invoices >30d overdue at as_of = end
    as_of_date = last_day(end)
    rows2 = conn.execute(
        """
        SELECT invoice_id, client_id, amount_cents, due_date
        FROM invoices
        WHERE issue_date <= ? AND (paid_date IS NULL OR paid_date > ?)
        """,
        [as_of_date, as_of_date],
    ).fetchall()
    client_overdue30: dict[str, list[tuple[str, int, int]]] = defaultdict(
        list
    )  # client -> list of (inv_id, days_overdue, amount)
    for inv_id, cid, amt, due_d in rows2:
        days_overdue = (as_of_date - due_d).days
        if days_overdue > 30:
            client_overdue30[str(cid)].append((str(inv_id), days_overdue, int(amt)))
    for cid, invs in client_overdue30.items():
        if len(invs) >= 2:
            total_overdue_cents = sum(a for _, _, a in invs)
            has_over60 = any(d > 60 for _, d, _ in invs)
            sev4: Severity = "high" if has_over60 else "medium"
            # get client name
            cname_row = conn.execute(
                "SELECT name FROM clients WHERE client_id = ?", [cid]
            ).fetchone()
            cname = str(cname_row[0]) if cname_row else cid
            desc = (
                f"Overdue concentration: {cname} ({cid}) has "
                f"{len(invs)} invoices > 30 days overdue "
                f"(total {_format_brl_cents(total_overdue_cents)})."
            )
            anomalies.append(
                Anomaly(
                    type="overdue_concentration",
                    severity=sev4,
                    month=None,
                    client_id=cid,
                    category=None,
                    impact=money(total_overdue_cents),
                    description=desc,
                    evidence={
                        "overdue_invoices_count_gt30": len(invs),
                        "total_overdue_cents": total_overdue_cents,
                        "max_days_overdue": max(d for _, d, _ in invs),
                    },
                )
            )

    # sort by severity, impact desc, type, month, client_id
    anomalies.sort(
        key=lambda a: (
            _severity_rank(a.severity),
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
