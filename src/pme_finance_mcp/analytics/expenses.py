"""Expense breakdown analytics by category for a single month."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

import duckdb
from pydantic import BaseModel

from pme_finance_mcp.analytics.common import (
    NON_OPERATING_CATEGORIES,
    available_months,
    require_range,
)
from pme_finance_mcp.models import AnalyticsResult, Money, money, pct
from pme_finance_mcp.periods import add_months


class CategoryExpense(BaseModel):
    """Expense totals for a category in the period and its comparison month."""

    category: str
    amount: Money
    compare_amount: Money
    delta: Money
    delta_pct: Decimal | None


class ExpenseBreakdown(AnalyticsResult):
    """Expense breakdown of a month compared to a previous month."""

    period: str
    compare_to: str
    categories: list[CategoryExpense]
    total: Money
    compare_total: Money
    total_delta: Money
    total_delta_pct: Decimal | None


def monthly_category_totals(conn: duckdb.DuckDBPyConnection) -> dict[str, dict[str, int]]:
    """Return operating category totals by month.

    Operating categories are all expense categories except ``NON_OPERATING_CATEGORIES``
    (taxes and profit_distribution). Categories include contractors. Returns a mapping of
    category -> {month: cents}.
    """

    rows = conn.execute(
        f"""
        SELECT category, strftime(date, '%Y-%m') AS month, SUM(amount_cents)
        FROM expenses
        WHERE category NOT IN ({", ".join("?" for _ in NON_OPERATING_CATEGORIES)})
        GROUP BY 1, 2
        """,  # noqa: S608 - only '?' placeholders built from a module constant; values are bound
        list(NON_OPERATING_CATEGORIES),
    ).fetchall()
    result: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for category, month, total in rows:
        result[str(category)][str(month)] += int(total)
    return {category: dict(months) for category, months in result.items()}


def _category_totals_for_month(conn: duckdb.DuckDBPyConnection, month: str) -> dict[str, int]:
    rows = conn.execute(
        f"""
        SELECT category, SUM(amount_cents)
        FROM expenses
        WHERE strftime(date, '%Y-%m') = ?
          AND category NOT IN ({", ".join("?" for _ in NON_OPERATING_CATEGORIES)})
        GROUP BY 1
        """,  # noqa: S608 - only '?' placeholders built from a module constant; values are bound
        [month, *NON_OPERATING_CATEGORIES],
    ).fetchall()
    return {str(category): int(total) for category, total in rows}


def expense_breakdown(
    conn: duckdb.DuckDBPyConnection, period: str, compare_to: str | None = None
) -> ExpenseBreakdown:
    """Compute expense breakdown for ``period`` against ``compare_to``.

    ``compare_to`` defaults to the previous month. If that previous month is outside the
    available data, compare amounts are zero and ``delta_pct`` is ``None``. Both months are
    validated.
    """

    require_range(conn, period, period)

    if compare_to is None:
        prev_month = add_months(period, -1)
        months = available_months(conn)
        if months and prev_month < months[0]:
            compare_to = prev_month
            compare_outside = True
        else:
            compare_to = prev_month
            compare_outside = False
        # outside previous month means zero comparison
        if not compare_outside:
            require_range(conn, compare_to, compare_to)
    else:
        compare_outside = False
        require_range(conn, compare_to, compare_to)

    period_totals = _category_totals_for_month(conn, period)
    if compare_outside:
        compare_totals: dict[str, int] = {}
    else:
        compare_totals = _category_totals_for_month(conn, compare_to)

    categories_set = set(period_totals) | set(compare_totals)
    categories: list[CategoryExpense] = []
    for category in categories_set:
        amount = period_totals.get(category, 0)
        compare_amount = compare_totals.get(category, 0)
        delta = amount - compare_amount
        # delta_pct: None when comparison is 0? "delta % (None when the comparison is 0)"
        delta_pct_val: Decimal | None
        if compare_outside or compare_amount == 0:
            delta_pct_val = None
        else:
            delta_pct_val = pct(delta, compare_amount)
        categories.append(
            CategoryExpense(
                category=category,
                amount=money(amount),
                compare_amount=money(compare_amount),
                delta=money(delta),
                delta_pct=delta_pct_val,
            )
        )

    # sorted by amount desc, then category
    categories.sort(key=lambda c: (-c.amount.cents, c.category))

    total = sum(period_totals.values())
    compare_total = 0 if compare_outside else sum(compare_totals.values())
    total_delta = total - compare_total
    if compare_outside or compare_total == 0:
        total_delta_pct_val: Decimal | None = None
    else:
        total_delta_pct_val = pct(total_delta, compare_total)

    return ExpenseBreakdown(
        period=period,
        compare_to=compare_to,
        categories=categories,
        total=money(total),
        compare_total=money(compare_total),
        total_delta=money(total_delta),
        total_delta_pct=total_delta_pct_val,
    )
