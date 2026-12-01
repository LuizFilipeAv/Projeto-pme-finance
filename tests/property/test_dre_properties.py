from datetime import date

import duckdb
from hypothesis import given, settings
from hypothesis import strategies as st

from pme_finance_mcp.analytics.dre import income_statement
from pme_finance_mcp.data.schema import PriorHistory
from tests.factories import balances, build_connection, expense, invoice

Amounts = tuple[int, int, int, int, int, int]


@settings(max_examples=50)
@given(
    amounts=st.tuples(
        st.integers(min_value=0, max_value=2_000_000),
        st.integers(min_value=0, max_value=2_000_000),
        st.integers(min_value=1, max_value=500_000),
        st.integers(min_value=1, max_value=500_000),
        st.integers(min_value=1, max_value=100_000),
        st.integers(min_value=1, max_value=100_000),
    )
)
def test_dre_identities_hold_for_random_amounts(amounts: Amounts) -> None:
    conn = _connection(amounts)
    rows = income_statement(conn, "2025-01", "2025-02", "month").rows
    rows += income_statement(conn, "2025-01", "2025-02", "total").rows

    for row in rows:
        assert row.net_revenue.cents == row.gross_revenue.cents - row.simples_tax.cents
        assert row.operating_result.cents == (
            row.net_revenue.cents - row.cost_of_services.cents - row.operating_expenses.cents
        )


def _connection(amounts: Amounts) -> duckdb.DuckDBPyConnection:
    jan_revenue, feb_revenue, contractors, rent, das, distribution = amounts
    prior = [
        PriorHistory(month=f"2024-{m:02d}", gross_revenue_cents=1_000_000, payroll_cents=0)
        for m in range(1, 13)
    ]
    return build_connection(
        prior_history=prior,
        invoices=[
            invoice("I1", "C01", date(2025, 1, 5), jan_revenue),
            invoice("I2", "C01", date(2025, 2, 5), feb_revenue),
        ],
        expenses=[
            expense("E1", date(2025, 1, 10), "contractors", contractors),
            expense("E2", date(2025, 1, 11), "rent", rent),
            expense("E3", date(2025, 2, 10), "taxes", das),
            expense("E4", date(2025, 2, 11), "profit_distribution", distribution),
        ],
        bank_balance=balances((date(2025, 1, 31), 1), (date(2025, 2, 28), 2)),
    )
