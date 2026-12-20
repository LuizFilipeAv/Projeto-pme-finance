"""Build small in-memory DuckDB datasets by hand for analytics tests."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date

import duckdb
from pydantic import BaseModel

from pme_finance_mcp.data.schema import (
    COLUMNS,
    DDL,
    TABLES,
    BankBalance,
    Client,
    Contract,
    Expense,
    Invoice,
    PayrollEntry,
    PriorHistory,
)


def build_connection(
    *,
    clients: Sequence[Client] = (),
    contracts: Sequence[Contract] = (),
    invoices: Sequence[Invoice] = (),
    expenses: Sequence[Expense] = (),
    payroll: Sequence[PayrollEntry] = (),
    bank_balance: Sequence[BankBalance] = (),
    prior_history: Sequence[PriorHistory] = (),
    data_version: str = "test",
) -> duckdb.DuckDBPyConnection:
    """Create the schema in memory and insert the given rows."""
    conn = duckdb.connect(":memory:")
    for table in TABLES:
        conn.execute(DDL[table])
    rows: dict[str, Sequence[BaseModel]] = {
        "clients": clients,
        "contracts": contracts,
        "invoices": invoices,
        "expenses": expenses,
        "payroll": payroll,
        "bank_balance": bank_balance,
        "prior_history": prior_history,
    }
    for table, table_rows in rows.items():
        columns = COLUMNS[table]
        quoted = ", ".join(f'"{column}"' for column in columns)
        placeholders = ", ".join("?" for _ in columns)
        for row in table_rows:
            values = [_sql_value(getattr(row, column)) for column in columns]
            conn.execute(f"INSERT INTO {table} ({quoted}) VALUES ({placeholders})", values)  # noqa: S608 - table and columns come from module constants
    conn.execute("CREATE TABLE metadata (key VARCHAR, value VARCHAR)")
    conn.execute("INSERT INTO metadata VALUES ('data_version', ?)", [data_version])
    return conn


def _sql_value(value: object) -> object:
    if isinstance(value, dict):
        return json.dumps(value, sort_keys=True)
    return value


def invoice(
    invoice_id: str,
    client_id: str,
    issue: date,
    amount_cents: int,
    *,
    paid: date | None = None,
    due: date | None = None,
    contract_id: str = "K001",
) -> Invoice:
    return Invoice(
        invoice_id=invoice_id,
        client_id=client_id,
        contract_id=contract_id,
        issue_date=issue,
        due_date=due or issue,
        amount_cents=amount_cents,
        paid_date=paid,
        paid_amount_cents=amount_cents if paid else 0,
    )


def expense(
    expense_id: str,
    day: date,
    category: str,
    amount_cents: int,
    *,
    vendor: str = "Vendor",
    client_id: str | None = None,
    recurring: bool = False,
) -> Expense:
    return Expense.model_validate(
        {
            "expense_id": expense_id,
            "date": day,
            "category": category,
            "subcategory": "test",
            "amount_cents": amount_cents,
            "vendor": vendor,
            "allocated_client_id": client_id,
            "is_recurring": recurring,
        }
    )


def employee(
    month: str,
    employee_id: str,
    gross_cents: int,
    hours: dict[str, int] | None = None,
    *,
    charges_cents: int | None = None,
    role: str = "designer",
) -> PayrollEntry:
    return PayrollEntry.model_validate(
        {
            "month": month,
            "employee_id": employee_id,
            "role": role,
            "gross_salary_cents": gross_cents,
            "employer_charges_cents": gross_cents * 8 // 100
            if charges_cents is None
            else charges_cents,
            "pro_labore_cents": 0,
            "monthly_hours": 160,
            "allocated_hours_by_client": hours or {},
        }
    )


def partner(month: str, employee_id: str, pro_labore_cents: int) -> PayrollEntry:
    return PayrollEntry(
        month=month,
        employee_id=employee_id,
        role="partner",
        gross_salary_cents=0,
        employer_charges_cents=0,
        pro_labore_cents=pro_labore_cents,
        monthly_hours=0,
        allocated_hours_by_client={},
    )


def balances(*month_end_cents: tuple[date, int]) -> list[BankBalance]:
    return [BankBalance(date=day, balance_cents=cents) for day, cents in month_end_cents]
