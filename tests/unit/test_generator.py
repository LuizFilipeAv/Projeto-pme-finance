"""Tests for the deterministic synthetic data generator."""

from __future__ import annotations

from datetime import date
from hashlib import sha256
from pathlib import Path

import pytest

from pme_finance_mcp.data.generator import Dataset, generate, write_dataset
from pme_finance_mcp.data.loader import connect
from pme_finance_mcp.data.roster import OPENING_BALANCE_CENTS
from pme_finance_mcp.data.schema import TABLES
from pme_finance_mcp.periods import iter_months, last_day, month_of


@pytest.fixture(scope="module")
def dataset() -> Dataset:
    return generate()


def _payroll_total(dataset: Dataset, month: str) -> int:
    return sum(
        row.gross_salary_cents + row.employer_charges_cents + row.pro_labore_cents
        for row in dataset.payroll
        if row.month == month
    )


def _assert_no_floats(value: object) -> None:
    if isinstance(value, float):
        raise AssertionError("float value found in dataset")
    if isinstance(value, dict):
        for item in value.values():
            _assert_no_floats(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _assert_no_floats(item)


def test_same_seed_is_equal_and_other_seed_changes_payment_dates(dataset: Dataset) -> None:
    assert generate() == dataset
    other = generate(seed=43)
    assert any(
        left.paid_date != right.paid_date
        for left, right in zip(dataset.invoices, other.invoices, strict=True)
    )


def test_dataset_shape(dataset: Dataset) -> None:
    months = tuple(iter_months("2025-01", 24))
    assert len(dataset.bank_balance) == 24
    assert [row.month for row in dataset.prior_history] == [
        f"2024-{number:02d}" for number in range(1, 13)
    ]
    assert len(dataset.clients) == 20
    assert len(dataset.contracts) == 30
    assert len(dataset.payroll) == 10 * 24
    for month in months:
        assert sum(1 for row in dataset.payroll if row.month == month) == 10


def test_balance_identity_holds_every_month(dataset: Dataset) -> None:
    previous = int(OPENING_BALANCE_CENTS)
    for row in dataset.bank_balance:
        month = month_of(row.date)
        inflows = sum(
            invoice.paid_amount_cents
            for invoice in dataset.invoices
            if invoice.paid_date is not None and month_of(invoice.paid_date) == month
        )
        expenses = sum(
            expense.amount_cents for expense in dataset.expenses if month_of(expense.date) == month
        )
        expected = previous + inflows - expenses - _payroll_total(dataset, month)
        assert row.date == last_day(month)
        assert row.balance_cents == expected
        previous = int(row.balance_cents)


def test_hand_checked_values(dataset: Dataset) -> None:
    def invoice_total(client_id: str, month: str, contract_id: str | None = None) -> int:
        return sum(
            invoice.amount_cents
            for invoice in dataset.invoices
            if invoice.client_id == client_id
            and month_of(invoice.issue_date) == month
            and (contract_id is None or invoice.contract_id == contract_id)
        )

    social_contract = next(
        contract.contract_id
        for contract in dataset.contracts
        if contract.client_id == "C01" and contract.service_type == "social_media"
    )
    assert invoice_total("C01", "2025-01") == 2_400_000
    assert invoice_total("C01", "2025-02") == 3_500_000
    assert invoice_total("C01", "2026-02", social_contract) == 1_417_500

    def payroll_row(employee_id: str, month: str) -> tuple[int, int, int]:
        row = next(
            row for row in dataset.payroll if row.employee_id == employee_id and row.month == month
        )
        return (
            int(row.gross_salary_cents),
            int(row.employer_charges_cents),
            int(row.pro_labore_cents),
        )

    assert payroll_row("EMP01", "2025-01")[:2] == (240_000, 19_200)
    assert payroll_row("EMP01", "2025-12")[0] == 480_000
    assert payroll_row("EMP01", "2026-01")[0] == 252_000
    assert payroll_row("PTN01", "2026-02")[2] == 151_800
    assert payroll_row("PTN01", "2026-03")[2] == 900_000


def test_hours_allocation(dataset: Dataset) -> None:
    months = tuple(iter_months("2025-01", 24))
    for row in dataset.payroll:
        if row.employee_id.startswith("PTN"):
            assert row.allocated_hours_by_client == {}
            assert row.monthly_hours == 0
            continue
        assert row.monthly_hours == 160
        assert 0 < sum(row.allocated_hours_by_client.values()) <= 136
        assert all(hours > 0 for hours in row.allocated_hours_by_client.values())
    for month in months:
        social_employees = [
            row for row in dataset.payroll if row.month == month and row.role == "social_media"
        ]
        assert len(social_employees) == 2
        assert all("C07" in row.allocated_hours_by_client for row in social_employees)


def test_planted_scenarios(dataset: Dataset) -> None:
    equipment = [
        expense
        for expense in dataset.expenses
        if expense.date == date(2026, 2, 9)
        and expense.subcategory == "workstations"
        and expense.amount_cents == 7_000_000
    ]
    assert len(equipment) == 1

    duplicate = [
        expense
        for expense in dataset.expenses
        if expense.vendor == "Contábil Alfa"
        and expense.amount_cents == 180_000
        and expense.date in {date(2025, 9, 10), date(2025, 9, 12)}
    ]
    assert len(duplicate) == 2
    assert len({expense.expense_id for expense in duplicate}) == 2

    unpaid = [
        invoice
        for invoice in dataset.invoices
        if invoice.client_id == "C11"
        and month_of(invoice.issue_date) in {"2026-09", "2026-10", "2026-11"}
    ]
    assert len(unpaid) == 6
    assert all(invoice.paid_date is None and invoice.paid_amount_cents == 0 for invoice in unpaid)


def test_positive_integer_money(dataset: Dataset) -> None:
    rows = [
        *dataset.clients,
        *dataset.contracts,
        *dataset.invoices,
        *dataset.expenses,
        *dataset.payroll,
        *dataset.bank_balance,
        *dataset.prior_history,
    ]
    for row in rows:
        for field, value in row:
            _assert_no_floats(value)
            if field.endswith("_cents"):
                assert isinstance(value, int)
                assert not isinstance(value, bool)
    assert all(expense.amount_cents > 0 for expense in dataset.expenses)
    _assert_no_floats(dataset.metadata)
    assert isinstance(dataset.metadata["opening_balance_cents"], int)


def test_short_period_skips_later_plants() -> None:
    short = generate(months=6)
    period_end = short.bank_balance[-1].date
    assert len(short.bank_balance) == 6
    assert all(expense.date <= period_end for expense in short.expenses)
    assert all(invoice.issue_date <= period_end for invoice in short.invoices)
    assert not any(expense.subcategory == "annual_license" for expense in short.expenses)
    assert not any(expense.date == date(2026, 2, 9) for expense in short.expenses)
    assert not any(expense.date == date(2025, 9, 12) for expense in short.expenses)
    assert not any(invoice.issue_date.year == 2026 for invoice in short.invoices)
    assert all(
        row.pro_labore_cents == 151_800
        for row in short.payroll
        if row.employee_id.startswith("PTN")
    )


def test_write_dataset_is_deterministic_and_loadable(dataset: Dataset, tmp_path: Path) -> None:
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    first_version = write_dataset(dataset, first_dir)
    second_version = write_dataset(dataset, second_dir)
    assert first_version == second_version
    names = [f"{table}.csv" for table in TABLES] + ["metadata.json"]
    for name in names:
        assert (first_dir / name).read_bytes() == (second_dir / name).read_bytes()
    csv_bytes = b"".join((first_dir / f"{table}.csv").read_bytes() for table in TABLES)
    assert first_version == sha256(csv_bytes).hexdigest()[:12]
    metadata_text = (first_dir / "metadata.json").read_text(encoding="utf-8")
    assert metadata_text.endswith("\n")
    assert f'"data_version": "{first_version}"' in metadata_text

    connection = connect(first_dir)
    try:
        result = connection.execute("SELECT COUNT(*) FROM clients").fetchone()
        assert result is not None
        assert result[0] == 20
    finally:
        connection.close()
