from datetime import date

import duckdb
import pytest
from tests.factories import balances, build_connection, expense, invoice, partner

from pme_finance_mcp.analytics.common import (
    available_months,
    fixed_cost_by_month,
    require_range,
    tax_by_month,
    trailing_sum,
)
from pme_finance_mcp.data.schema import PriorHistory
from pme_finance_mcp.models import PeriodOutOfRangeError


@pytest.fixture
def conn() -> duckdb.DuckDBPyConnection:
    """2024: R$ 100k revenue and R$ 25k payroll per month. 2025-01..02 in the dataset.

    A pro-labore of R$ 61.000 in Jan/2025 lifts payroll12 of Feb to exactly 28% of RBT12.
    """
    prior = [
        PriorHistory(month=f"2024-{m:02d}", gross_revenue_cents=10_000_000, payroll_cents=2_500_000)
        for m in range(1, 13)
    ]
    return build_connection(
        prior_history=prior,
        invoices=[
            invoice("I1", "C01", date(2025, 1, 5), 10_000_000),
            invoice("I2", "C01", date(2025, 2, 5), 10_000_000),
        ],
        payroll=[partner("2025-01", "PTN01", 6_100_000), partner("2025-02", "PTN01", 100_000)],
        expenses=[
            expense("E1", date(2025, 1, 5), "rent", 500_000, recurring=True),
            expense("E2", date(2025, 1, 9), "travel", 70_000),
        ],
        bank_balance=balances((date(2025, 1, 31), 1), (date(2025, 2, 28), 2)),
    )


def test_available_months_and_range_validation(conn: duckdb.DuckDBPyConnection) -> None:
    assert available_months(conn) == ["2025-01", "2025-02"]
    assert require_range(conn, "2025-01", "2025-02") == ["2025-01", "2025-02"]
    with pytest.raises(PeriodOutOfRangeError, match="2025-01 to 2025-02"):
        require_range(conn, "2024-12", "2025-02")
    with pytest.raises(PeriodOutOfRangeError, match="after"):
        require_range(conn, "2025-02", "2025-01")


def test_tax_timeline_switches_annex_when_fator_r_reaches_28_percent(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    taxes = tax_by_month(conn)
    jan, feb = taxes["2025-01"], taxes["2025-02"]
    # Jan: RBT12 1.2M, payroll12 300k (25%) -> V: (1.2M x 20.5% - 17,100) / 1.2M = 19.075%
    assert (jan.rbt12, jan.payroll12, jan.annex, jan.tax) == (
        120_000_000,
        30_000_000,
        "V",
        1_907_500,
    )
    # Feb: payroll12 = 11 x 25k + 61k = 336k = 28% of 1.2M -> III: 156,360 / 1.2M = 13.03%
    assert (feb.payroll12, feb.annex, feb.tax) == (33_600_000, "III", 1_303_000)


def test_fixed_cost_is_payroll_plus_recurring_expenses(conn: duckdb.DuckDBPyConnection) -> None:
    assert fixed_cost_by_month(conn) == {"2025-01": 6_600_000, "2025-02": 100_000}


def test_trailing_sum_treats_missing_months_as_zero() -> None:
    assert trailing_sum({"2025-01": 5, "2024-12": 7}, "2025-02", 12) == 12
    assert trailing_sum({}, "2025-02", 12) == 0
