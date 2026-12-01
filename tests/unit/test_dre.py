from datetime import date
from decimal import Decimal

import duckdb
import pytest

from pme_finance_mcp.analytics.dre import income_statement
from pme_finance_mcp.data.schema import PriorHistory
from pme_finance_mcp.models import PeriodOutOfRangeError
from tests.factories import balances, build_connection, employee, expense, invoice, partner


@pytest.fixture
def conn() -> duckdb.DuckDBPyConnection:
    """Three months with R$ 10k invoices, R$ 1k rent and non-operating expenses."""
    prior = [
        PriorHistory(month=f"2024-{m:02d}", gross_revenue_cents=1_000_000, payroll_cents=0)
        for m in range(1, 13)
    ]
    return build_connection(
        prior_history=prior,
        invoices=[
            invoice("I1", "C01", date(2025, 1, 5), 1_000_000),
            invoice("I2", "C01", date(2025, 3, 5), 1_000_000),
        ],
        expenses=[
            expense("E1", date(2025, 1, 6), "contractors", 200_000),
            expense("E2", date(2025, 1, 7), "rent", 100_000),
            expense("E3", date(2025, 1, 8), "software", 50_000),
            expense("E4", date(2025, 1, 20), "taxes", 30_000),
            expense("E5", date(2025, 1, 28), "profit_distribution", 40_000),
            expense("E6", date(2025, 2, 7), "rent", 100_000),
            expense("E7", date(2025, 2, 20), "taxes", 20_000),
            expense("E8", date(2025, 2, 28), "profit_distribution", 10_000),
            expense("E9", date(2025, 3, 6), "contractors", 50_000),
            expense("E10", date(2025, 3, 8), "marketing", 70_000),
            expense("E11", date(2025, 3, 20), "taxes", 25_000),
            expense("E12", date(2025, 3, 28), "profit_distribution", 15_000),
        ],
        payroll=[
            employee("2025-01", "EMP01", 100_000),
            partner("2025-01", "PTN01", 20_000),
            employee("2025-02", "EMP01", 100_000),
            employee("2025-03", "EMP01", 100_000),
        ],
        bank_balance=balances(
            (date(2025, 1, 31), 1), (date(2025, 2, 28), 2), (date(2025, 3, 31), 3)
        ),
    )


def test_month_rows_are_hand_computed(conn: duckdb.DuckDBPyConnection) -> None:
    rows = {row.period: row for row in income_statement(conn, "2025-01", "2025-03", "month").rows}
    jan, feb, mar = rows["2025-01"], rows["2025-02"], rows["2025-03"]

    # Jan: tax 1,000,000 x 15.5% = 155,000; payroll 108,000 + contractors 200,000 = 328,000.
    # Net 845,000 - 328,000 - (rent 100,000 + software 50,000) = 367,000; 367/1,000 = 36.70%.
    assert (jan.gross_revenue.cents, jan.simples_tax.cents, jan.net_revenue.cents) == (
        1_000_000,
        155_000,
        845_000,
    )
    assert jan.cost_of_services.cents == 328_000
    assert jan.operating_expenses.cents == 150_000
    assert jan.operating_result.cents == 367_000
    assert jan.operating_margin_pct == Decimal("36.70")
    assert jan.annex == "V"

    # Feb: 0 - 0 tax = 0 net; 0 - 108,000 payroll - 100,000 rent = -208,000.
    assert (feb.gross_revenue.cents, feb.simples_tax.cents, feb.net_revenue.cents) == (0, 0, 0)
    assert (feb.cost_of_services.cents, feb.operating_expenses.cents) == (108_000, 100_000)
    assert feb.operating_result.cents == -208_000
    assert feb.operating_margin_pct is None

    # Mar: 1,000,000 - 155,000 = 845,000; 845,000 - (108,000 + 50,000) - 70,000 = 617,000.
    assert mar.cost_of_services.cents == 158_000
    assert mar.operating_result.cents == 617_000
    assert mar.operating_margin_pct == Decimal("61.70")


def test_total_row_matches_sum_of_month_rows(conn: duckdb.DuckDBPyConnection) -> None:
    monthly = income_statement(conn, "2025-01", "2025-03", "month").rows
    total = income_statement(conn, "2025-01", "2025-03").rows[0]

    # Gross 1M + 0 + 1M = 2M; tax 155k + 0 + 155k = 310k; result 367k - 208k + 617k = 776k.
    assert total.period == "total"
    assert total.gross_revenue.cents == 2_000_000
    assert total.simples_tax.cents == 310_000
    assert total.net_revenue.cents == 1_690_000
    # Direct cost 328k + 108k + 158k = 594k; operating 150k + 100k + 70k = 320k.
    assert total.cost_of_services.cents == 594_000
    assert total.operating_expenses.cents == 320_000
    assert total.operating_result.cents == 776_000
    assert total.operating_margin_pct == Decimal("38.80")
    assert total.annex is None

    for field in (
        "gross_revenue",
        "simples_tax",
        "net_revenue",
        "cost_of_services",
        "operating_expenses",
        "operating_result",
    ):
        assert getattr(total, field).cents == sum(getattr(row, field).cents for row in monthly), (
            field
        )

    # Rent 100k + 100k = 200k; software 50k; marketing 70k; keys sorted by category name.
    expected_categories = {"marketing": 70_000, "rent": 200_000, "software": 50_000}
    assert {
        name: value.cents for name, value in total.operating_expenses_by_category.items()
    } == expected_categories
    assert list(total.operating_expenses_by_category) == sorted(expected_categories)


def test_taxes_and_distributions_are_excluded_but_contractors_are_direct_cost(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    rows = {row.period: row for row in income_statement(conn, "2025-01", "2025-03", "month").rows}
    categories = rows["2025-01"].operating_expenses_by_category

    assert "taxes" not in categories
    assert "profit_distribution" not in categories
    assert "contractors" not in categories
    assert {name: value.cents for name, value in categories.items()} == {
        "rent": 100_000,
        "software": 50_000,
    }
    # Direct cost stays 128,000 payroll + 200,000 contractors, ignoring 70,000 non-operating.
    assert rows["2025-01"].cost_of_services.cents == 328_000


def test_out_of_range_month_raises(conn: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(PeriodOutOfRangeError, match="2025-01 to 2025-03"):
        income_statement(conn, "2024-12", "2025-02")
