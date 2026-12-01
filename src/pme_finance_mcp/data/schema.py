"""Table schemas and row models for the synthetic dataset."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"

ServiceType = Literal["social_media", "performance_ads", "consulting", "maintenance", "website"]
ClientStatus = Literal["active", "churned"]
ExpenseCategory = Literal[
    "rent",
    "utilities",
    "software",
    "accounting",
    "contractors",
    "marketing",
    "bank_fees",
    "office",
    "travel",
    "equipment",
    "taxes",
    "profit_distribution",
]
PayrollRole = Literal[
    "designer",
    "developer",
    "social_media",
    "account_manager",
    "ads_analyst",
    "partner",
]

TABLES: tuple[str, ...] = (
    "clients",
    "contracts",
    "invoices",
    "expenses",
    "payroll",
    "bank_balance",
    "prior_history",
)

DDL: dict[str, str] = {
    "clients": """
        CREATE TABLE clients (
            client_id VARCHAR PRIMARY KEY,
            name VARCHAR NOT NULL,
            segment VARCHAR NOT NULL,
            since DATE NOT NULL,
            status VARCHAR NOT NULL
        )
    """,
    "contracts": """
        CREATE TABLE contracts (
            contract_id VARCHAR PRIMARY KEY,
            client_id VARCHAR NOT NULL,
            service_type VARCHAR NOT NULL,
            monthly_fee_cents BIGINT NOT NULL,
            start DATE NOT NULL,
            "end" DATE,
            billing_day INTEGER NOT NULL
        )
    """,
    "invoices": """
        CREATE TABLE invoices (
            invoice_id VARCHAR PRIMARY KEY,
            client_id VARCHAR NOT NULL,
            contract_id VARCHAR NOT NULL,
            issue_date DATE NOT NULL,
            due_date DATE NOT NULL,
            amount_cents BIGINT NOT NULL,
            paid_date DATE,
            paid_amount_cents BIGINT NOT NULL
        )
    """,
    "expenses": """
        CREATE TABLE expenses (
            expense_id VARCHAR PRIMARY KEY,
            date DATE NOT NULL,
            category VARCHAR NOT NULL,
            subcategory VARCHAR NOT NULL,
            amount_cents BIGINT NOT NULL,
            vendor VARCHAR NOT NULL,
            allocated_client_id VARCHAR,
            is_recurring BOOLEAN NOT NULL
        )
    """,
    "payroll": """
        CREATE TABLE payroll (
            month VARCHAR NOT NULL,
            employee_id VARCHAR NOT NULL,
            role VARCHAR NOT NULL,
            gross_salary_cents BIGINT NOT NULL,
            employer_charges_cents BIGINT NOT NULL,
            pro_labore_cents BIGINT NOT NULL,
            monthly_hours INTEGER NOT NULL,
            allocated_hours_by_client JSON NOT NULL,
            PRIMARY KEY (month, employee_id)
        )
    """,
    "bank_balance": """
        CREATE TABLE bank_balance (
            date DATE PRIMARY KEY,
            balance_cents BIGINT NOT NULL
        )
    """,
    "prior_history": """
        CREATE TABLE prior_history (
            month VARCHAR PRIMARY KEY,
            gross_revenue_cents BIGINT NOT NULL,
            payroll_cents BIGINT NOT NULL
        )
    """,
}


class Client(BaseModel):
    """Client row."""

    model_config = ConfigDict(frozen=True)

    client_id: str
    name: str
    segment: str
    since: date
    status: ClientStatus


class Contract(BaseModel):
    """Contract row. Monetary fields are in cents."""

    model_config = ConfigDict(frozen=True)

    contract_id: str
    client_id: str
    service_type: ServiceType
    monthly_fee_cents: int
    start: date
    end: date | None
    billing_day: int


class Invoice(BaseModel):
    """Invoice row. Monetary fields are in cents."""

    model_config = ConfigDict(frozen=True)

    invoice_id: str
    client_id: str
    contract_id: str
    issue_date: date
    due_date: date
    amount_cents: int
    paid_date: date | None
    paid_amount_cents: int


class Expense(BaseModel):
    """Expense row. Monetary fields are in cents."""

    model_config = ConfigDict(frozen=True)

    expense_id: str
    date: date
    category: ExpenseCategory
    subcategory: str
    amount_cents: int
    vendor: str
    allocated_client_id: str | None
    is_recurring: bool


class PayrollEntry(BaseModel):
    """Payroll row. Monetary fields are in cents."""

    model_config = ConfigDict(frozen=True)

    month: str = Field(pattern=MONTH_PATTERN)
    employee_id: str
    role: PayrollRole
    gross_salary_cents: int
    employer_charges_cents: int
    pro_labore_cents: int
    monthly_hours: int
    allocated_hours_by_client: dict[str, int]


class BankBalance(BaseModel):
    """Bank balance row. Monetary fields are in cents."""

    model_config = ConfigDict(frozen=True)

    date: date
    balance_cents: int


class PriorHistory(BaseModel):
    """Prior history row. Monetary fields are in cents."""

    model_config = ConfigDict(frozen=True)

    month: str = Field(pattern=MONTH_PATTERN)
    gross_revenue_cents: int
    payroll_cents: int


COLUMNS: dict[str, tuple[str, ...]] = {
    "clients": ("client_id", "name", "segment", "since", "status"),
    "contracts": (
        "contract_id",
        "client_id",
        "service_type",
        "monthly_fee_cents",
        "start",
        "end",
        "billing_day",
    ),
    "invoices": (
        "invoice_id",
        "client_id",
        "contract_id",
        "issue_date",
        "due_date",
        "amount_cents",
        "paid_date",
        "paid_amount_cents",
    ),
    "expenses": (
        "expense_id",
        "date",
        "category",
        "subcategory",
        "amount_cents",
        "vendor",
        "allocated_client_id",
        "is_recurring",
    ),
    "payroll": (
        "month",
        "employee_id",
        "role",
        "gross_salary_cents",
        "employer_charges_cents",
        "pro_labore_cents",
        "monthly_hours",
        "allocated_hours_by_client",
    ),
    "bank_balance": ("date", "balance_cents"),
    "prior_history": ("month", "gross_revenue_cents", "payroll_cents"),
}
