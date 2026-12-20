"""Unit tests for dataset CSV writing and DuckDB loading."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import BaseModel

from pme_finance_mcp.data.loader import DatasetError, connect, write_csv
from pme_finance_mcp.data.schema import (
    BankBalance,
    Client,
    Contract,
    Expense,
    Invoice,
    PayrollEntry,
    PriorHistory,
)


def _write_metadata(data_dir: Path) -> None:
    metadata = {
        "company": {"name": "Ipê Studio Digital Ltda.", "tax_regime": "simples_nacional"},
        "seed": 42,
        "start_month": "2024-01",
        "end_month": "2024-02",
        "months": 2,
        "opening_balance_cents": 95000000,
        "data_version": "0123456789ab",
    }
    text = json.dumps(metadata, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    (data_dir / "metadata.json").write_text(text, encoding="utf-8")


def _write_dataset(data_dir: Path) -> None:
    rows: dict[str, list[BaseModel]] = {
        "clients": [
            Client(
                client_id="C01",
                name="Alpha Ltda",
                segment="logistics",
                since=date(2024, 1, 1),
                status="active",
            ),
            Client(
                client_id="C02",
                name="Beta Ltda",
                segment="health",
                since=date(2023, 6, 1),
                status="churned",
            ),
        ],
        "contracts": [
            Contract(
                contract_id="K001",
                client_id="C01",
                service_type="social_media",
                monthly_fee_cents=100000,
                start=date(2024, 1, 1),
                end=None,
                billing_day=5,
            ),
            Contract(
                contract_id="K002",
                client_id="C02",
                service_type="consulting",
                monthly_fee_cents=200000,
                start=date(2024, 2, 1),
                end=date(2024, 12, 31),
                billing_day=10,
            ),
        ],
        "invoices": [
            Invoice(
                invoice_id="INV-202401-001",
                client_id="C01",
                contract_id="K001",
                issue_date=date(2024, 1, 5),
                due_date=date(2024, 1, 20),
                amount_cents=100000,
                paid_date=date(2024, 1, 18),
                paid_amount_cents=100000,
            ),
            Invoice(
                invoice_id="INV-202401-002",
                client_id="C01",
                contract_id="K001",
                issue_date=date(2024, 1, 5),
                due_date=date(2024, 1, 20),
                amount_cents=200000,
                paid_date=None,
                paid_amount_cents=0,
            ),
            Invoice(
                invoice_id="INV-202402-001",
                client_id="C02",
                contract_id="K002",
                issue_date=date(2024, 2, 10),
                due_date=date(2024, 2, 25),
                amount_cents=300000,
                paid_date=date(2024, 3, 1),
                paid_amount_cents=300000,
            ),
        ],
        "expenses": [
            Expense(
                expense_id="E00001",
                date=date(2024, 1, 2),
                category="software",
                subcategory="workspace",
                amount_cents=10000,
                vendor="Workspace Suite",
                allocated_client_id=None,
                is_recurring=True,
            ),
            Expense(
                expense_id="E00002",
                date=date(2024, 1, 3),
                category="contractors",
                subcategory="video_editing",
                amount_cents=20000,
                vendor="Video Lab",
                allocated_client_id="C01",
                is_recurring=False,
            ),
            Expense(
                expense_id="E00003",
                date=date(2024, 2, 4),
                category="rent",
                subcategory="office_rent",
                amount_cents=30000,
                vendor="Central Imóveis",
                allocated_client_id=None,
                is_recurring=True,
            ),
        ],
        "payroll": [
            PayrollEntry(
                month="2024-01",
                employee_id="EMP01",
                role="designer",
                gross_salary_cents=240000,
                employer_charges_cents=19200,
                pro_labore_cents=0,
                monthly_hours=160,
                allocated_hours_by_client={"C01": 40, "C02": 20},
            ),
            PayrollEntry(
                month="2024-01",
                employee_id="PTN01",
                role="partner",
                gross_salary_cents=0,
                employer_charges_cents=0,
                pro_labore_cents=151800,
                monthly_hours=0,
                allocated_hours_by_client={},
            ),
        ],
        "bank_balance": [
            BankBalance(date=date(2024, 1, 31), balance_cents=500000),
            BankBalance(date=date(2024, 2, 29), balance_cents=700000),
        ],
        "prior_history": [
            PriorHistory(month="2023-11", gross_revenue_cents=9500000, payroll_cents=2400000),
            PriorHistory(month="2023-12", gross_revenue_cents=9600000, payroll_cents=2400000),
        ],
    }
    for table, table_rows in rows.items():
        write_csv(data_dir / f"{table}.csv", table, table_rows)
    _write_metadata(data_dir)


def test_connect_loads_tiny_dataset(tmp_path: Path) -> None:
    _write_dataset(tmp_path)
    connection = connect(tmp_path)
    try:
        counts = {
            "clients": 2,
            "contracts": 2,
            "invoices": 3,
            "expenses": 3,
            "payroll": 2,
            "bank_balance": 2,
            "prior_history": 2,
        }
        for table, expected in counts.items():
            row = connection.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608 - table comes from a fixed test mapping
            assert row is not None
            assert row[0] == expected

        unpaid = connection.execute(
            "SELECT paid_date, paid_amount_cents FROM invoices WHERE invoice_id = 'INV-202401-002'"
        ).fetchone()
        assert unpaid == (None, 0)

        total = connection.execute("SELECT SUM(amount_cents) FROM invoices").fetchone()
        assert total is not None
        assert total[0] == 600000

        hours = connection.execute(
            "SELECT CAST(json_extract(allocated_hours_by_client, '$.C01') AS INTEGER) "
            "FROM payroll WHERE employee_id = 'EMP01'"
        ).fetchone()
        assert hours == (40,)

        flags = connection.execute(
            "SELECT is_recurring FROM expenses ORDER BY expense_id"
        ).fetchall()
        assert flags == [(True,), (False,), (True,)]

        metadata = connection.execute("SELECT key, value FROM metadata ORDER BY key").fetchall()
        assert metadata == [
            ("data_version", "0123456789ab"),
            ("end_month", "2024-02"),
            ("opening_balance_cents", "95000000"),
            ("start_month", "2024-01"),
        ]
    finally:
        connection.close()


def test_connect_raises_when_csv_file_is_missing(tmp_path: Path) -> None:
    _write_dataset(tmp_path)
    (tmp_path / "invoices.csv").unlink()
    with pytest.raises(DatasetError, match=r"invoices\.csv"):
        connect(tmp_path)


def test_write_csv_produces_exact_bytes(tmp_path: Path) -> None:
    path = tmp_path / "expenses.csv"
    write_csv(
        path,
        "expenses",
        [
            Expense(
                expense_id="E00001",
                date=date(2024, 1, 2),
                category="software",
                subcategory="workspace",
                amount_cents=10000,
                vendor="Workspace Suite",
                allocated_client_id=None,
                is_recurring=True,
            )
        ],
    )
    expected = (
        "expense_id,date,category,subcategory,amount_cents,vendor,allocated_client_id,"
        "is_recurring\n"
        "E00001,2024-01-02,software,workspace,10000,Workspace Suite,,true\n"
    )
    assert path.read_bytes() == expected.encode("utf-8")
