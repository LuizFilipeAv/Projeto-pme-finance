"""Client-level profitability for an inclusive month range."""

from __future__ import annotations

import json
from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
from typing import cast

import duckdb
from pydantic import BaseModel

from pme_finance_mcp.analytics.common import NON_OPERATING_CATEGORIES, require_range
from pme_finance_mcp.models import AnalyticsResult, Money, money, pct
from pme_finance_mcp.periods import first_day, last_day

MAX_TOP_N = 50
MIN_TOP_N = 1
CONCENTRATION_THRESHOLD_PCT = Decimal("30")


class ClientMargin(BaseModel):
    """Allocated revenue and cost of one client."""

    client_id: str
    name: str
    revenue: Money
    labor_cost: Money
    direct_expenses: Money
    allocated_cost: Money
    margin: Money
    margin_pct: Decimal | None
    revenue_share_pct: Decimal | None
    hours: int


class MarginByClient(AnalyticsResult):
    """Client margin table plus range totals and concentration facts."""

    start: str
    end: str
    clients: list[ClientMargin]
    total_revenue: Money
    total_allocated_cost: Money
    unallocated_cost: Money
    largest_client_id: str | None
    largest_revenue_share_pct: Decimal | None
    concentration_risk: bool
    negative_margin_clients: list[ClientMargin]
    truncated: bool


def margin_by_client(
    conn: duckdb.DuckDBPyConnection, start: str, end: str, top_n: int = 10
) -> MarginByClient:
    """Compute revenue, allocated cost and margin per client for `start`..`end`."""
    if not MIN_TOP_N <= top_n <= MAX_TOP_N:
        raise ValueError(f"top_n must be between {MIN_TOP_N} and {MAX_TOP_N}")
    require_range(conn, start, end)
    day_start = first_day(start)
    day_end = last_day(end)

    names = {
        str(client_id): str(name)
        for client_id, name in conn.execute("SELECT client_id, name FROM clients").fetchall()
    }
    revenue: dict[str, int] = defaultdict(int)
    for client_id, amount in conn.execute(
        """
        SELECT client_id, SUM(amount_cents)
        FROM invoices
        WHERE issue_date BETWEEN ? AND ?
        GROUP BY 1
        """,
        [day_start, day_end],
    ).fetchall():
        revenue[str(client_id)] += int(amount)

    direct: dict[str, int] = defaultdict(int)
    for client_id, amount in conn.execute(
        f"""
        SELECT allocated_client_id, SUM(amount_cents)
        FROM expenses
        WHERE date BETWEEN ? AND ?
          AND allocated_client_id IS NOT NULL
          AND category NOT IN ({", ".join("?" for _ in NON_OPERATING_CATEGORIES)})
        GROUP BY 1
        """,  # noqa: S608 - only '?' placeholders built from a module constant; values are bound
        [day_start, day_end, *NON_OPERATING_CATEGORIES],
    ).fetchall():
        direct[str(client_id)] += int(amount)

    exact_labor: dict[str, Fraction] = defaultdict(Fraction)
    hours: dict[str, int] = defaultdict(int)
    payroll_total = 0
    for _month, gross, charges, pro_labore, monthly_hours, allocations in conn.execute(
        """
        SELECT month, gross_salary_cents, employer_charges_cents,
               pro_labore_cents, monthly_hours, allocated_hours_by_client
        FROM payroll
        WHERE month BETWEEN ? AND ?
        """,
        [start, end],
    ).fetchall():
        payroll_total += int(gross) + int(charges) + int(pro_labore)
        if int(monthly_hours) == 0:
            continue
        rate = Fraction(int(gross) + int(charges), int(monthly_hours))
        allocation = cast(dict[str, int], json.loads(str(allocations)))
        for client_id, client_hours in allocation.items():
            exact_labor[client_id] += rate * client_hours
            hours[client_id] += client_hours

    labor = {client_id: round(value) for client_id, value in exact_labor.items()}
    client_ids = set(revenue) | set(direct) | set(labor)
    total_revenue = sum(revenue.values())
    total_allocated_cost = sum(
        labor.get(client_id, 0) + direct.get(client_id, 0) for client_id in client_ids
    )

    row = conn.execute(
        f"""
        SELECT COALESCE(SUM(amount_cents), 0)
        FROM expenses
        WHERE date BETWEEN ? AND ?
          AND category NOT IN ({", ".join("?" for _ in NON_OPERATING_CATEGORIES)})
        """,  # noqa: S608 - only '?' placeholders built from a module constant; values are bound
        [day_start, day_end, *NON_OPERATING_CATEGORIES],
    ).fetchone()
    operating_expenses = int(row[0]) if row is not None else 0
    unallocated_cost = payroll_total + operating_expenses - total_allocated_cost

    all_clients = [
        _client_margin(
            client_id,
            names=names,
            revenue=revenue,
            labor=labor,
            direct=direct,
            hours=hours,
            total_revenue=total_revenue,
        )
        for client_id in client_ids
    ]
    by_revenue = sorted(all_clients, key=lambda row: (-row.revenue.cents, row.client_id))
    by_margin = sorted(all_clients, key=lambda row: (row.margin.cents, row.client_id))
    largest = by_revenue[0] if by_revenue and total_revenue > 0 else None
    largest_share = largest.revenue_share_pct if largest is not None else None

    return MarginByClient(
        start=start,
        end=end,
        clients=by_revenue[:top_n],
        total_revenue=money(total_revenue),
        total_allocated_cost=money(total_allocated_cost),
        unallocated_cost=money(unallocated_cost),
        largest_client_id=largest.client_id if largest is not None else None,
        largest_revenue_share_pct=largest_share,
        concentration_risk=largest_share is not None
        and largest_share > CONCENTRATION_THRESHOLD_PCT,
        negative_margin_clients=[row for row in by_margin if row.margin.cents < 0],
        truncated=len(by_revenue) > top_n,
    )


def _client_margin(
    client_id: str,
    *,
    names: dict[str, str],
    revenue: dict[str, int],
    labor: dict[str, int],
    direct: dict[str, int],
    hours: dict[str, int],
    total_revenue: int,
) -> ClientMargin:
    revenue_cents = revenue.get(client_id, 0)
    labor_cents = labor.get(client_id, 0)
    direct_cents = direct.get(client_id, 0)
    allocated_cents = labor_cents + direct_cents
    margin_cents = revenue_cents - allocated_cents
    return ClientMargin(
        client_id=client_id,
        name=names.get(client_id, client_id),
        revenue=money(revenue_cents),
        labor_cost=money(labor_cents),
        direct_expenses=money(direct_cents),
        allocated_cost=money(allocated_cents),
        margin=money(margin_cents),
        margin_pct=pct(margin_cents, revenue_cents),
        revenue_share_pct=pct(revenue_cents, total_revenue),
        hours=hours.get(client_id, 0),
    )
