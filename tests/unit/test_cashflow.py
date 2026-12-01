from datetime import date
from decimal import Decimal

import duckdb
import pytest

from pme_finance_mcp.analytics.cashflow import cash_flow
from pme_finance_mcp.models import PeriodOutOfRangeError
from tests.factories import balances, build_connection, employee, expense, invoice


@pytest.fixture
def conn() -> duckdb.DuckDBPyConnection:
    """Three coherent months: opening 100k, closing 357k / 89k / 266k cents."""
    connection = build_connection(
        invoices=[
            invoice("I1", "C01", date(2025, 1, 5), 500_000, paid=date(2025, 1, 10)),
            invoice("I2", "C01", date(2025, 2, 5), 300_000, paid=date(2025, 3, 5)),
            invoice("I3", "C01", date(2025, 3, 5), 100_000, paid=date(2025, 3, 20)),
        ],
        expenses=[
            expense("E1", date(2025, 1, 2), "rent", 100_000, recurring=True),
            expense("E2", date(2025, 1, 3), "software", 20_000),
            expense("E3", date(2025, 1, 20), "taxes", 10_000),
            expense("E4", date(2025, 1, 28), "profit_distribution", 5_000),
            expense("E5", date(2025, 2, 2), "rent", 100_000, recurring=True),
            expense("E6", date(2025, 2, 10), "office", 30_000),
            expense("E7", date(2025, 2, 20), "taxes", 20_000),
            expense("E8", date(2025, 2, 28), "profit_distribution", 10_000),
            expense("E9", date(2025, 3, 2), "rent", 100_000, recurring=True),
            expense("E10", date(2025, 3, 20), "taxes", 15_000),
        ],
        payroll=[
            employee("2025-01", "EMP01", 100_000),
            employee("2025-02", "EMP01", 100_000),
            employee("2025-03", "EMP01", 100_000),
        ],
        bank_balance=balances(
            (date(2025, 1, 31), 357_000),
            (date(2025, 2, 28), 89_000),
            (date(2025, 3, 31), 266_000),
        ),
    )
    connection.execute(
        "INSERT INTO metadata (key, value) VALUES ('opening_balance_cents', '100000')"
    )
    return connection


def test_monthly_outflows_and_closing_balances(conn: duckdb.DuckDBPyConnection) -> None:
    result = cash_flow(conn, "2025-01", "2025-03")
    jan, feb, mar = result.months

    # Jan: payroll 108k + operating (rent 100k + software 20k) + tax 10k + distribution 5k = 243k;
    # 100k opening + 500k inflows - 243k = 357k closing.
    assert (
        jan.opening_balance.cents,
        jan.inflows.cents,
        jan.payroll_outflow.cents,
        jan.operating_outflow.cents,
        jan.tax_outflow.cents,
        jan.distribution_outflow.cents,
        jan.total_outflows.cents,
        jan.net_flow.cents,
        jan.closing_balance.cents,
    ) == (100_000, 500_000, 108_000, 120_000, 10_000, 5_000, 243_000, 257_000, 357_000)

    # Feb: 108k + (rent 100k + office 30k) + 20k + 10k = 268k; 357k + 0 - 268k = 89k.
    assert (
        feb.opening_balance.cents,
        feb.inflows.cents,
        feb.operating_outflow.cents,
        feb.total_outflows.cents,
        feb.closing_balance.cents,
    ) == (357_000, 0, 130_000, 268_000, 89_000)

    # Mar: 108k + 100k + 15k + 0 = 223k; the Feb invoice is paid here: 89k + 400k - 223k = 266k.
    assert (
        mar.opening_balance.cents,
        mar.inflows.cents,
        mar.payroll_outflow.cents,
        mar.operating_outflow.cents,
        mar.tax_outflow.cents,
        mar.distribution_outflow.cents,
        mar.total_outflows.cents,
        mar.closing_balance.cents,
    ) == (89_000, 400_000, 108_000, 100_000, 15_000, 0, 223_000, 266_000)

    # Fixed cost is 108k payroll + 100k recurring rent = 208k in every month.
    assert [row.fixed_cost_avg_3m.cents for row in result.months] == [208_000] * 3


def test_identity_opening_plus_net_flow_equals_closing(conn: duckdb.DuckDBPyConnection) -> None:
    result = cash_flow(conn, "2025-01", "2025-03")

    # Jan 100k + 500k - 243k = 357k; Feb 357k + 0 - 268k = 89k; Mar 89k + 400k - 223k = 266k.
    for row, opening in zip(result.months, (100_000, 357_000, 89_000), strict=True):
        assert row.opening_balance.cents == opening
        assert row.closing_balance.cents == (
            row.opening_balance.cents + row.inflows.cents - row.total_outflows.cents
        )


def test_runway_and_summary(conn: duckdb.DuckDBPyConnection) -> None:
    result = cash_flow(conn, "2025-01", "2025-03")

    # 357k / 208k = 1.72; 89k / 208k = 0.43; 266k / 208k = 1.28 (half-even, 2 places).
    assert [row.runway_months for row in result.months] == [
        Decimal("1.72"),
        Decimal("0.43"),
        Decimal("1.28"),
    ]
    assert result.total_inflows.cents == 500_000 + 0 + 400_000 == 900_000
    assert result.total_outflows.cents == 243_000 + 268_000 + 223_000 == 734_000
    assert result.lowest_runway_month == "2025-02"
    assert result.months_below_one_month_runway == ["2025-02"]


def test_opening_balance_without_metadata_is_derived_from_closing(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    conn.execute("DELETE FROM metadata WHERE key = 'opening_balance_cents'")

    result = cash_flow(conn, "2025-01", "2025-01")

    # 357k closing - (500k inflows - 243k outflows = 257k net) = 100k opening.
    assert result.months[0].opening_balance.cents == 100_000


def test_runway_is_none_when_fixed_cost_is_zero() -> None:
    conn = build_connection(
        invoices=[invoice("I1", "C01", date(2025, 1, 5), 100_000, paid=date(2025, 1, 6))],
        expenses=[expense("E1", date(2025, 1, 7), "software", 20_000)],
        bank_balance=balances((date(2025, 1, 31), 80_000)),
    )

    result = cash_flow(conn, "2025-01", "2025-01")
    row = result.months[0]

    # No payroll and no recurring expense: fixed cost mean is 0, so runway cannot be computed.
    assert row.fixed_cost_avg_3m.cents == 0
    assert row.runway_months is None
    assert result.lowest_runway_month is None
    assert result.months_below_one_month_runway == []


def test_out_of_range_month_raises(conn: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(PeriodOutOfRangeError, match="2025-01 to 2025-03"):
        cash_flow(conn, "2025-01", "2025-04")
