from datetime import date
from decimal import Decimal

import duckdb
import pytest
from tests.factories import balances, build_connection, employee, expense, invoice, partner

from pme_finance_mcp.analytics.clients import margin_by_client
from pme_finance_mcp.data.schema import Client

MONTHS = ("2025-01", "2025-02", "2025-03")
CLIENTS = tuple(
    Client(
        client_id=f"C{number:02d}",
        name=f"Client {number:02d}",
        segment="test",
        since=date(2024, 1, 1),
        status="active",
    )
    for number in range(1, 7)
)


@pytest.fixture
def conn() -> duckdb.DuckDBPyConnection:
    """Three months with one fractional-cent payroll hour per month for C01."""
    payroll = [
        employee(month, "EMP01", 200_000, {"C01": 1}, charges_cents=16_072) for month in MONTHS
    ]
    return build_connection(
        clients=CLIENTS,
        invoices=[
            invoice("I-C01", "C01", date(2025, 1, 10), 310_000),
            invoice("I-C02", "C02", date(2025, 2, 10), 200_000),
            invoice("I-C03", "C03", date(2025, 2, 11), 170_000),
            invoice("I-C04", "C04", date(2025, 3, 10), 160_000),
            invoice("I-C05", "C05", date(2025, 3, 11), 160_000),
        ],
        expenses=[
            expense("E-C01", date(2025, 1, 2), "software", 50_000, client_id="C01"),
            expense("E-C01-TAX", date(2025, 1, 3), "taxes", 12_345, client_id="C01"),
            expense("E-C06", date(2025, 2, 2), "marketing", 80_000, client_id="C06"),
            expense("E-RENT", date(2025, 1, 5), "rent", 300_000, recurring=True),
            expense("E-TAX", date(2025, 2, 20), "taxes", 90_000),
            expense("E-DIST", date(2025, 3, 31), "profit_distribution", 70_000),
        ],
        payroll=[*payroll, partner("2025-01", "PTN01", 100_000)],
        bank_balance=balances(
            (date(2025, 1, 31), 1),
            (date(2025, 2, 28), 2),
            (date(2025, 3, 31), 3),
        ),
    )


def test_labor_rounds_once_per_client(conn: duckdb.DuckDBPyConnection) -> None:
    result = margin_by_client(conn, "2025-01", "2025-03", top_n=6)
    c01 = next(row for row in result.clients if row.client_id == "C01")

    # (200000 + 16072) / 160 = 1350.45 cents/hour; 3 x 1h = 4051.35 -> 4051 once
    # (rounding each month would give 1350 x 3 = 4050).
    assert c01.labor_cost.cents == 4_051
    assert c01.hours == 3
    # C01 direct cost is 50000: the allocated taxes row of 12345 is excluded.
    assert c01.direct_expenses.cents == 50_000
    # 4051 labor + 50000 direct = 54051 allocated; 310000 - 54051 = 255949 margin.
    assert c01.allocated_cost.cents == 54_051
    assert c01.margin.cents == 255_949


def test_revenue_share_and_concentration_risk(conn: duckdb.DuckDBPyConnection) -> None:
    result = margin_by_client(conn, "2025-01", "2025-03", top_n=1)
    c01 = result.clients[0]

    # 310000 / (310000 + 200000 + 170000 + 160000 + 160000) = 31.00%.
    assert result.total_revenue.cents == 1_000_000
    assert c01.revenue_share_pct == Decimal("31.00")
    assert result.largest_client_id == "C01"
    assert result.largest_revenue_share_pct == Decimal("31.00")
    assert result.concentration_risk is True
    assert len(result.clients) == 1
    assert result.truncated is True


def test_negative_margin_client_is_complete_when_truncated(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    result = margin_by_client(conn, "2025-01", "2025-03", top_n=1)

    # C06 has 0 revenue and 80000 direct cost, so its margin is -80000.
    assert [row.client_id for row in result.negative_margin_clients] == ["C06"]
    assert result.negative_margin_clients[0].margin.cents == -80_000
    assert result.negative_margin_clients[0].margin_pct is None
    assert "C06" not in [row.client_id for row in result.clients]


def test_unallocated_cost_excludes_taxes_and_distributions(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    result = margin_by_client(conn, "2025-01", "2025-03", top_n=6)

    # Allocated: (4051 + 50000) for C01 + 80000 for C06 = 134051.
    assert result.total_allocated_cost.cents == 134_051
    # Payroll: 3 x (200000 + 16072) + 100000 pro-labore = 748216.
    # Operating expenses: 50000 + 80000 + 300000 rent = 430000 (taxes and draws excluded).
    # 748216 + 430000 - 134051 = 1044165.
    assert result.unallocated_cost.cents == 1_044_165


def test_rows_sorted_by_revenue_then_client_id(conn: duckdb.DuckDBPyConnection) -> None:
    result = margin_by_client(conn, "2025-01", "2025-03", top_n=6)
    assert [row.client_id for row in result.clients] == [
        "C01",
        "C02",
        "C03",
        "C04",
        "C05",
        "C06",
    ]


@pytest.mark.parametrize("top_n", [0, -1, 51])
def test_top_n_out_of_range(conn: duckdb.DuckDBPyConnection, top_n: int) -> None:
    with pytest.raises(ValueError, match="top_n"):
        margin_by_client(conn, "2025-01", "2025-03", top_n=top_n)
