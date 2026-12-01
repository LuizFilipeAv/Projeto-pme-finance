from datetime import date

from hypothesis import given, settings
from hypothesis import strategies as st

from pme_finance_mcp.analytics.clients import margin_by_client
from pme_finance_mcp.data.schema import Client
from pme_finance_mcp.periods import first_day, last_day
from tests.factories import balances, build_connection, employee, expense, invoice

MONTHS = ("2025-01", "2025-02", "2025-03")
CLIENTS = ("C01", "C02", "C03")
OPERATING_CATEGORIES = ("rent", "software", "contractors", "travel")
CATEGORIES = (*OPERATING_CATEGORIES, "taxes", "profit_distribution")
EMPLOYEES = ("EMP01", "EMP02", "EMP03")

invoice_spec = st.tuples(
    st.sampled_from(MONTHS),
    st.sampled_from(CLIENTS),
    st.integers(min_value=0, max_value=100_000),
)
expense_spec = st.tuples(
    st.sampled_from(MONTHS),
    st.sampled_from(CATEGORIES),
    st.one_of(st.none(), st.sampled_from(CLIENTS)),
    st.integers(min_value=0, max_value=50_000),
)
payroll_spec = st.dictionaries(
    st.tuples(st.sampled_from(MONTHS), st.sampled_from(EMPLOYEES)),
    st.tuples(
        st.integers(min_value=0, max_value=200_000),
        st.integers(min_value=0, max_value=20_000),
        st.dictionaries(
            st.sampled_from(CLIENTS),
            st.integers(min_value=0, max_value=160),
            max_size=3,
        ),
    ),
    max_size=6,
)


@settings(max_examples=50, deadline=None)
@given(
    invoices=st.lists(invoice_spec, max_size=8),
    expenses=st.lists(expense_spec, max_size=8),
    payroll=payroll_spec,
)
def test_allocated_plus_unallocated_matches_payroll_and_operating_expenses(
    invoices: list[tuple[str, str, int]],
    expenses: list[tuple[str, str, str | None, int]],
    payroll: dict[tuple[str, str], tuple[int, int, dict[str, int]]],
) -> None:
    conn = build_connection(
        clients=[
            Client(
                client_id=client_id,
                name=f"Client {client_id}",
                segment="test",
                since=date(2024, 1, 1),
                status="active",
            )
            for client_id in CLIENTS
        ],
        invoices=[
            invoice(f"INV-{index}", client_id, first_day(month), cents)
            for index, (month, client_id, cents) in enumerate(invoices)
        ],
        expenses=[
            expense(f"E-{index}", first_day(month), category, cents, client_id=client_id)
            for index, (month, category, client_id, cents) in enumerate(expenses)
        ],
        payroll=[
            employee(month, employee_id, gross, hours, charges_cents=charges)
            for (month, employee_id), (gross, charges, hours) in payroll.items()
        ],
        bank_balance=balances(*[(last_day(month), 0) for month in MONTHS]),
    )

    result = margin_by_client(conn, MONTHS[0], MONTHS[-1], top_n=10)
    payroll_total = sum(gross + charges for gross, charges, _hours in payroll.values())
    operating_total = sum(
        cents
        for _month, category, _client_id, cents in expenses
        if category in OPERATING_CATEGORIES
    )

    assert result.total_revenue.cents == sum(cents for _month, _client_id, cents in invoices)
    # total_revenue - allocated - unallocated == total_revenue - (payroll + operating expenses).
    assert result.total_allocated_cost.cents + result.unallocated_cost.cents == (
        payroll_total + operating_total
    )
