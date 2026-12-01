"""Unit tests for expense breakdown analytics."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from tests.factories import balances, build_connection, expense

from pme_finance_mcp.analytics.expenses import expense_breakdown, monthly_category_totals


def test_expense_breakdown_default_compare_to_and_categories() -> None:
    # Jan 2026: software 10000, rent 20000; Feb: software 15000, rent 10000
    expenses = [
        expense("E1", date(2026, 1, 5), "software", 10_000, vendor="V"),
        expense("E2", date(2026, 1, 5), "rent", 20_000, vendor="V"),
        expense("E3", date(2026, 2, 5), "software", 15_000, vendor="V"),
        expense("E4", date(2026, 2, 5), "rent", 10_000, vendor="V"),
    ]
    conn = build_connection(
        expenses=expenses,
        bank_balance=balances((date(2026, 1, 31), 0), (date(2026, 2, 28), 0)),
    )
    res = expense_breakdown(conn, "2026-02")  # compare_to defaults to 2026-01
    assert res.period == "2026-02"
    assert res.compare_to == "2026-01"
    # categories: software 15000 (desc) then rent 10000
    assert len(res.categories) == 2
    assert res.categories[0].category == "software"
    assert res.categories[0].amount.cents == 15_000
    assert res.categories[0].compare_amount.cents == 10_000
    # delta 5000; delta_pct 50.00%
    assert res.categories[0].delta.cents == 5_000
    assert res.categories[0].delta_pct == Decimal("50.00")
    assert res.categories[1].category == "rent"
    assert res.categories[1].amount.cents == 10_000
    assert res.categories[1].compare_amount.cents == 20_000
    # delta -10000; delta_pct -50.00%
    assert res.categories[1].delta.cents == -10_000
    assert res.categories[1].delta_pct == Decimal("-50.00")
    # totals 25000 vs 30000, delta -5000, -16.67%
    assert res.total.cents == 25_000
    assert res.compare_total.cents == 30_000
    assert res.total_delta.cents == -5_000
    assert res.total_delta_pct == Decimal("-16.67")


def test_expense_breakdown_category_only_in_one_month() -> None:
    expenses = [
        expense("E1", date(2026, 1, 5), "rent", 10_000, vendor="V"),
        expense("E2", date(2026, 2, 5), "software", 7_000, vendor="V"),
    ]
    conn = build_connection(
        expenses=expenses,
        bank_balance=balances((date(2026, 1, 31), 0), (date(2026, 2, 28), 0)),
    )
    res = expense_breakdown(conn, "2026-02", compare_to="2026-01")
    cats = {c.category: c for c in res.categories}
    assert "software" in cats
    assert "rent" in cats
    assert cats["software"].amount.cents == 7_000
    assert cats["software"].compare_amount.cents == 0
    assert cats["software"].delta_pct is None
    assert cats["rent"].amount.cents == 0
    assert cats["rent"].compare_amount.cents == 10_000
    assert cats["rent"].delta.cents == -10_000
    assert cats["rent"].delta_pct == Decimal("-100.00")


def test_expense_breakdown_first_month_compare_outside_data() -> None:
    expenses = [
        expense("E1", date(2026, 1, 5), "software", 5_000, vendor="V"),
    ]
    conn = build_connection(
        expenses=expenses,
        bank_balance=balances((date(2026, 1, 31), 0), (date(2026, 2, 28), 0)),
    )
    res = expense_breakdown(conn, "2026-01")  # prev outside data
    assert res.period == "2026-01"
    assert res.compare_to == "2025-12"
    assert len(res.categories) == 1
    assert res.categories[0].amount.cents == 5_000
    assert res.categories[0].compare_amount.cents == 0
    assert res.categories[0].delta.cents == 5_000
    assert res.categories[0].delta_pct is None
    assert res.total_delta_pct is None


def test_monthly_category_totals_excludes_non_operating() -> None:
    expenses = [
        expense("E1", date(2026, 1, 5), "software", 1000, vendor="V"),
        expense("E2", date(2026, 1, 6), "taxes", 9999, vendor="RF"),
        expense("E3", date(2026, 1, 7), "profit_distribution", 8888, vendor="S"),
    ]
    conn = build_connection(
        expenses=expenses,
        bank_balance=balances(
            (date(2026, 1, 31), 0),
        ),
    )
    totals = monthly_category_totals(conn)
    assert "taxes" not in totals
    assert "profit_distribution" not in totals
    assert totals["software"]["2026-01"] == 1000
