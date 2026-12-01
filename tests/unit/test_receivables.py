from datetime import date, timedelta

import duckdb
import pytest
from tests.factories import balances, build_connection, invoice

from pme_finance_mcp.analytics.receivables import receivables_aging
from pme_finance_mcp.data.schema import Client
from pme_finance_mcp.models import PeriodOutOfRangeError

AS_OF = date(2025, 1, 31)
CLIENTS = tuple(
    Client(
        client_id=f"C{number:02d}",
        name=f"Client {number:02d}",
        segment="test",
        since=date(2024, 1, 1),
        status="active",
    )
    for number in range(1, 4)
)
DAYS = (0, 1, 30, 31, 60, 61, 90, 91)
AMOUNTS = (10_000, 11_000, 12_000, 13_000, 14_000, 15_000, 16_000, 17_000)


@pytest.fixture
def conn() -> duckdb.DuckDBPyConnection:
    """One-month dataset with one C01 invoice at every aging boundary."""
    boundary_invoices = []
    for days, cents in zip(DAYS, AMOUNTS, strict=True):
        due = AS_OF - timedelta(days=days)
        boundary_invoices.append(
            invoice(
                f"INV-{days}",
                "C01",
                due - timedelta(days=15),
                cents,
                due=due,
            )
        )
    paid_due = AS_OF - timedelta(days=10)
    return build_connection(
        clients=CLIENTS,
        invoices=[
            *boundary_invoices,
            invoice(
                "INV-PAID-AFTER",
                "C02",
                paid_due - timedelta(days=15),
                20_000,
                due=paid_due,
                paid=AS_OF + timedelta(days=1),
            ),
            invoice("INV-FUTURE", "C03", AS_OF + timedelta(days=1), 99_999),
            invoice("INV-PAID-ON", "C03", date(2025, 1, 1), 50_000, due=AS_OF, paid=AS_OF),
            invoice(
                "INV-PAID-BEFORE",
                "C03",
                date(2025, 1, 1),
                60_000,
                due=AS_OF - timedelta(days=5),
                paid=AS_OF - timedelta(days=1),
            ),
        ],
        bank_balance=balances((AS_OF, 1)),
    )


def test_buckets_at_exact_day_boundaries(conn: duckdb.DuckDBPyConnection) -> None:
    result = receivables_aging(conn, AS_OF)
    c01 = next(row for row in result.clients if row.client_id == "C01")

    # 0 -> not_due; 1+30 -> 23000; 31+60 -> 27000; 61+90 -> 31000; 91 -> 17000.
    assert (
        c01.not_due.cents,
        c01.d1_30.cents,
        c01.d31_60.cents,
        c01.d61_90.cents,
        c01.d90_plus.cents,
    ) == (10_000, 23_000, 27_000, 31_000, 17_000)
    assert c01.total_open.cents == 108_000
    # 23000 + 27000 + 31000 + 17000 = 98000 overdue.
    assert c01.total_overdue.cents == 98_000
    assert c01.overdue_invoices == 7
    assert c01.oldest_days_overdue == 91
    assert c01.overdue_invoice_ids == [
        "INV-1",
        "INV-30",
        "INV-31",
        "INV-60",
        "INV-61",
        "INV-90",
        "INV-91",
    ]


def test_paid_after_as_of_is_open_and_later_issues_are_ignored(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    result = receivables_aging(conn, AS_OF)

    # The 10-day-overdue C02 invoice of 20000 stays open: paid on 2025-02-01.
    # The C03 invoice issued 2025-02-01 (99999) and both paid invoices are excluded.
    assert (result.not_due.cents, result.d1_30.cents) == (10_000, 43_000)
    assert result.d31_60.cents == 27_000
    assert result.d61_90.cents == 31_000
    assert result.d90_plus.cents == 17_000
    assert result.total_open.cents == 128_000
    assert result.total_overdue.cents == 118_000
    assert [row.client_id for row in result.clients] == ["C01", "C02"]
    assert result.clients[1].overdue_invoice_ids == ["INV-PAID-AFTER"]


def test_default_as_of_is_last_dataset_month(conn: duckdb.DuckDBPyConnection) -> None:
    assert receivables_aging(conn).as_of == AS_OF


@pytest.mark.parametrize("day", [date(2024, 12, 31), date(2025, 2, 1)])
def test_as_of_outside_data_raises(conn: duckdb.DuckDBPyConnection, day: date) -> None:
    with pytest.raises(PeriodOutOfRangeError, match="outside the available data"):
        receivables_aging(conn, day)
