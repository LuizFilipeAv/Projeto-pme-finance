"""Deterministic generator for the synthetic pme-finance-mcp dataset."""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

from pydantic import BaseModel

from pme_finance_mcp.data.loader import write_csv
from pme_finance_mcp.data.roster import (
    ALLOCATABLE_HOURS,
    CLIENTS,
    COMPANY,
    DISTRIBUTION_COVER,
    DISTRIBUTION_STEP_CENTS,
    EMPLOYEES,
    FEE_ANNUAL_INCREASE,
    FGTS_RATE,
    HOURS_PER_MONTH,
    OPENING_BALANCE_CENTS,
    OVERSERVED_CLIENT_ID,
    OVERSERVED_WEIGHT_MULTIPLIER,
    PARTNERS,
    PRIOR_PAYROLL_DECEMBER_CENTS,
    PRIOR_PAYROLL_MONTHLY_CENTS,
    PRIOR_REVENUE_END_CENTS,
    PRIOR_REVENUE_START_CENTS,
    PRO_LABORE_RAISE_MONTH,
    PRO_LABORE_RAISED_CENTS,
    RECURRING_EXPENSES,
    RENT_ANNUAL_INCREASE,
    ROLE_SERVICES,
    SOFTWARE_ANNUAL_INCREASE,
)
from pme_finance_mcp.data.schema import (
    TABLES,
    BankBalance,
    Client,
    Contract,
    Expense,
    ExpenseCategory,
    Invoice,
    PayrollEntry,
    PriorHistory,
    ServiceType,
)
from pme_finance_mcp.money import Cents, pct_of, sum_cents, to_cents
from pme_finance_mcp.periods import (
    add_months,
    first_day,
    iter_months,
    last_day,
    month_of,
    parse_month,
)
from pme_finance_mcp.tax.simples import annex_for, monthly_tax

_A4_MONTHS = frozenset({"2026-09", "2026-10", "2026-11"})
_A6_PAYMENT_DATE = date(2026, 3, 20)
_A6_EQUIPMENT_DATE = date(2026, 2, 9)
_A2_LICENSE_DATE = date(2026, 5, 18)
_A7_DUPLICATE_DATE = date(2025, 9, 12)
_BASE_EQUIPMENT_DATE = date(2025, 7, 14)
_OFFICE_SUPPLY_VENDORS = ("Papelaria Central", "Kalunga Express", "Mercado do Escritório")
_TRAVEL_VENDOR = "Viagens Rápidas"
_EQUIPMENT_VENDOR = "TecnoMaster Equipamentos"
_DAS_VENDOR = "Receita Federal - DAS"
_DISTRIBUTION_VENDOR = "Sócios - distribuição de lucros"
_JITTER_SCALE = Decimal(10000)
_DEV_SPRINT_SHARE = Decimal("0.3")


@dataclass(frozen=True, slots=True)
class Dataset:
    """One tuple of rows per table, plus generation metadata."""

    clients: tuple[Client, ...]
    contracts: tuple[Contract, ...]
    invoices: tuple[Invoice, ...]
    expenses: tuple[Expense, ...]
    payroll: tuple[PayrollEntry, ...]
    bank_balance: tuple[BankBalance, ...]
    prior_history: tuple[PriorHistory, ...]
    metadata: dict[str, object]


@dataclass(slots=True)
class _ContractRecord:
    contract_id: str
    client_id: str
    service_type: ServiceType
    base_fee_cents: Cents
    start: date
    end: date | None
    billing_day: int = 0


@dataclass(frozen=True, slots=True)
class _ActiveContract:
    client_id: str
    service_type: ServiceType
    fee_cents: Cents


@dataclass(slots=True)
class _InvoiceData:
    invoice_id: str
    client_id: str
    contract_id: str
    issue_date: date
    due_date: date
    amount_cents: Cents
    paid_date: date | None = None
    paid_amount_cents: int = 0


@dataclass(frozen=True, slots=True)
class _ExpenseData:
    date: date
    category: ExpenseCategory
    subcategory: str
    amount_cents: Cents
    vendor: str
    allocated_client_id: str | None
    is_recurring: bool


def _first_raise_year(start_month: str) -> int:
    return parse_month(start_month)[0] + 1


def _in_period(day: date, period_start: date, period_end: date) -> bool:
    return period_start <= day <= period_end


def _increase(cents: Cents, rate: Decimal) -> Cents:
    return Cents(int(cents) + int(pct_of(cents, rate)))


def _to_whole_reais(cents: Cents) -> Cents:
    reais = (Decimal(int(cents)) / Decimal(100)).quantize(Decimal(1), rounding=ROUND_HALF_EVEN)
    return Cents(int(reais * 100))


def _yearly_increases(base: Cents, month: str, first_raise_year: int, rate: Decimal) -> Cents:
    value = int(base)
    year = parse_month(month)[0]
    for raise_year in range(first_raise_year, year + 1):
        if month >= f"{raise_year}-01":
            value = int(_increase(Cents(value), rate))
    return Cents(value)


def _is_active(contract: _ContractRecord, month: str) -> bool:
    return contract.start <= last_day(month) and (
        contract.end is None or contract.end >= first_day(month)
    )


def _fee_in_month(contract: _ContractRecord, month: str, first_raise_year: int) -> Cents:
    fee = int(contract.base_fee_cents)
    if contract.service_type != "website" and contract.end is None:
        year = parse_month(month)[0]
        for raise_year in range(first_raise_year, year + 1):
            if month >= f"{raise_year}-01" and contract.start < date(raise_year, 1, 1):
                fee = int(_increase(Cents(fee), FEE_ANNUAL_INCREASE))
    return Cents(fee)


def _build_contracts(rng: random.Random, period_start: date) -> list[_ContractRecord]:
    records: list[_ContractRecord] = []
    for client in CLIENTS:
        for spec in client.contracts:
            start = max(spec.start if spec.start is not None else period_start, period_start)
            records.append(
                _ContractRecord(
                    contract_id=f"K{len(records) + 1:03d}",
                    client_id=client.client_id,
                    service_type=spec.service_type,
                    base_fee_cents=spec.monthly_fee_cents,
                    start=start,
                    end=spec.end,
                )
            )
    for record in records:
        record.billing_day = rng.randint(1, 10)
    return records


def _build_fees_and_active(
    contracts: Sequence[_ContractRecord], period: Sequence[str], first_raise_year: int
) -> tuple[dict[str, dict[str, Cents]], dict[str, tuple[_ActiveContract, ...]]]:
    fees: dict[str, dict[str, Cents]] = {}
    active: dict[str, tuple[_ActiveContract, ...]] = {}
    for month in period:
        month_fees: dict[str, Cents] = {}
        month_active: list[_ActiveContract] = []
        for contract in contracts:
            if not _is_active(contract, month):
                continue
            fee = _fee_in_month(contract, month, first_raise_year)
            month_fees[contract.contract_id] = fee
            month_active.append(_ActiveContract(contract.client_id, contract.service_type, fee))
        fees[month] = month_fees
        active[month] = tuple(month_active)
    return fees, active


def _build_prior_history(start_month: str) -> list[PriorHistory]:
    start = Decimal(int(PRIOR_REVENUE_START_CENTS)) / Decimal(100)
    end = Decimal(int(PRIOR_REVENUE_END_CENTS)) / Decimal(100)
    rows: list[PriorHistory] = []
    for index in range(12):
        month = add_months(start_month, index - 12)
        revenue = to_cents(start + (end - start) * Decimal(index) / Decimal(11))
        payroll = (
            PRIOR_PAYROLL_DECEMBER_CENTS
            if parse_month(month)[1] == 12
            else PRIOR_PAYROLL_MONTHLY_CENTS
        )
        rows.append(
            PriorHistory(
                month=month,
                gross_revenue_cents=revenue,
                payroll_cents=payroll,
            )
        )
    return rows


def _employee_gross(base: Cents, month: str, first_raise_year: int) -> Cents:
    gross = _yearly_increases(base, month, first_raise_year, FEE_ANNUAL_INCREASE)
    if parse_month(month)[1] == 12:
        gross = Cents(int(gross) * 2)
    return gross


def _allocate_hours(role: str, active: Sequence[_ActiveContract]) -> dict[str, int]:
    services = ROLE_SERVICES[role]
    weights: dict[str, int] = {}
    for contract in active:
        if contract.service_type in services:
            weights[contract.client_id] = weights.get(contract.client_id, 0) + int(
                contract.fee_cents
            )
    if OVERSERVED_CLIENT_ID in weights:
        weights[OVERSERVED_CLIENT_ID] *= OVERSERVED_WEIGHT_MULTIPLIER
    total = sum(weights.values())
    if total <= 0:
        return {}
    shares = {
        client_id: divmod(weight * ALLOCATABLE_HOURS, total)
        for client_id, weight in weights.items()
    }
    allocated = {client_id: share[0] for client_id, share in shares.items()}
    remaining = ALLOCATABLE_HOURS - sum(allocated.values())
    ordered = sorted(shares, key=lambda client_id: (-shares[client_id][1], client_id))
    for client_id in ordered[:remaining]:
        allocated[client_id] += 1
    return {client_id: hours for client_id, hours in sorted(allocated.items()) if hours > 0}


def _build_payroll(
    period: Sequence[str],
    active_by_month: dict[str, tuple[_ActiveContract, ...]],
    first_raise_year: int,
    pro_labore_raise_active: bool,
) -> tuple[list[PayrollEntry], dict[str, Cents]]:
    rows: list[PayrollEntry] = []
    totals: dict[str, Cents] = {}
    for month in period:
        month_total = 0
        for employee in EMPLOYEES:
            gross = _employee_gross(employee.gross_salary_cents, month, first_raise_year)
            charges = pct_of(gross, FGTS_RATE)
            entry = PayrollEntry(
                month=month,
                employee_id=employee.employee_id,
                role=employee.role,
                gross_salary_cents=gross,
                employer_charges_cents=charges,
                pro_labore_cents=Cents(0),
                monthly_hours=HOURS_PER_MONTH,
                allocated_hours_by_client=_allocate_hours(employee.role, active_by_month[month]),
            )
            rows.append(entry)
            month_total += int(gross) + int(charges)
        for partner in PARTNERS:
            pro_labore = (
                PRO_LABORE_RAISED_CENTS
                if pro_labore_raise_active and month >= PRO_LABORE_RAISE_MONTH
                else partner.pro_labore_cents
            )
            entry = PayrollEntry(
                month=month,
                employee_id=partner.employee_id,
                role="partner",
                gross_salary_cents=Cents(0),
                employer_charges_cents=Cents(0),
                pro_labore_cents=pro_labore,
                monthly_hours=0,
                allocated_hours_by_client={},
            )
            rows.append(entry)
            month_total += int(pro_labore)
        totals[month] = Cents(month_total)
    return rows, totals


def _build_invoices(
    period: Sequence[str],
    contracts: Sequence[_ContractRecord],
    fees_by_month: dict[str, dict[str, Cents]],
) -> list[_InvoiceData]:
    invoices: list[_InvoiceData] = []
    sequence_by_month: dict[str, int] = {}
    ordered = sorted(contracts, key=lambda contract: contract.contract_id)
    for month in period:
        year, mon = parse_month(month)
        for contract in ordered:
            if not _is_active(contract, month):
                continue
            if contract.service_type == "performance_ads" and mon == 1:
                continue
            fee = fees_by_month[month][contract.contract_id]
            issue_date = date(year, mon, contract.billing_day)
            due_date = issue_date + timedelta(days=15)
            sequence = sequence_by_month.get(month, 0) + 1
            sequence_by_month[month] = sequence
            invoices.append(
                _InvoiceData(
                    invoice_id=f"INV-{month.replace('-', '')}-{sequence:03d}",
                    client_id=contract.client_id,
                    contract_id=contract.contract_id,
                    issue_date=issue_date,
                    due_date=due_date,
                    amount_cents=fee,
                )
            )
    return invoices


def _assign_payments(
    rng: random.Random,
    invoices: list[_InvoiceData],
    period_end: date,
    a6_payment_active: bool,
) -> None:
    for invoice in sorted(invoices, key=lambda row: row.invoice_id):
        chance = rng.random()
        if chance < 0.70:
            delta = -rng.randint(0, 5)
        elif chance < 0.95:
            delta = rng.randint(1, 15)
        else:
            delta = rng.randint(16, 40)
        candidate = invoice.due_date + timedelta(days=delta)
        paid_date: date | None = None if candidate > period_end else candidate
        invoice.paid_date = paid_date
        invoice.paid_amount_cents = invoice.amount_cents if paid_date is not None else Cents(0)
    for invoice in invoices:
        if invoice.client_id == "C11" and month_of(invoice.issue_date) in _A4_MONTHS:
            invoice.paid_date = None
            invoice.paid_amount_cents = Cents(0)
        if (
            a6_payment_active
            and invoice.client_id == "C01"
            and month_of(invoice.issue_date) == "2026-02"
        ):
            invoice.paid_date = _A6_PAYMENT_DATE
            invoice.paid_amount_cents = invoice.amount_cents


def _build_base_expenses(
    rng: random.Random,
    period: Sequence[str],
    active_by_month: dict[str, tuple[_ActiveContract, ...]],
    period_start: date,
    period_end: date,
    *,
    first_raise_year: int,
) -> list[_ExpenseData]:
    expenses: list[_ExpenseData] = []
    for month in period:
        year, mon = parse_month(month)
        for spec in RECURRING_EXPENSES:
            amount = spec.amount_cents
            if spec.category == "rent":
                amount = _yearly_increases(amount, month, first_raise_year, RENT_ANNUAL_INCREASE)
            elif spec.category == "software":
                amount = _yearly_increases(
                    amount, month, first_raise_year, SOFTWARE_ANNUAL_INCREASE
                )
            if spec.jitter_pct:
                jitter = Decimal(rng.randint(-1500, 1500)) / _JITTER_SCALE
                amount = _to_whole_reais(pct_of(amount, Decimal(1) + jitter))
            expenses.append(
                _ExpenseData(
                    date=date(year, mon, spec.day),
                    category=spec.category,
                    subcategory=spec.subcategory,
                    amount_cents=amount,
                    vendor=spec.vendor,
                    allocated_client_id=spec.allocated_client_id,
                    is_recurring=True,
                )
            )
        supplies_amount = to_cents(rng.randint(200, 600))
        supplies_day = rng.randint(1, 28)
        supplies_vendor = _OFFICE_SUPPLY_VENDORS[rng.randrange(len(_OFFICE_SUPPLY_VENDORS))]
        expenses.append(
            _ExpenseData(
                date=date(year, mon, supplies_day),
                category="office",
                subcategory="supplies",
                amount_cents=supplies_amount,
                vendor=supplies_vendor,
                allocated_client_id=None,
                is_recurring=False,
            )
        )
        trip_count = rng.randint(0, 2)
        for _ in range(trip_count):
            trip_amount = to_cents(rng.randint(300, 1500))
            trip_day = rng.randint(1, 28)
            allocated = "C01" if rng.randint(0, 1) == 0 else None
            expenses.append(
                _ExpenseData(
                    date=date(year, mon, trip_day),
                    category="travel",
                    subcategory="client_visit",
                    amount_cents=trip_amount,
                    vendor=_TRAVEL_VENDOR,
                    allocated_client_id=allocated,
                    is_recurring=False,
                )
            )
        for contract in active_by_month[month]:
            if contract.service_type == "website":
                expenses.append(
                    _ExpenseData(
                        date=date(year, mon, 25),
                        category="contractors",
                        subcategory="web_development",
                        amount_cents=_to_whole_reais(pct_of(contract.fee_cents, _DEV_SPRINT_SHARE)),
                        vendor="Dev Sprint ME",
                        allocated_client_id=contract.client_id,
                        is_recurring=False,
                    )
                )
    if _in_period(_BASE_EQUIPMENT_DATE, period_start, period_end):
        expenses.append(
            _ExpenseData(
                date=_BASE_EQUIPMENT_DATE,
                category="equipment",
                subcategory="laptop",
                amount_cents=to_cents(8500),
                vendor=_EQUIPMENT_VENDOR,
                allocated_client_id=None,
                is_recurring=False,
            )
        )
    if _in_period(_A6_EQUIPMENT_DATE, period_start, period_end):
        expenses.append(
            _ExpenseData(
                date=_A6_EQUIPMENT_DATE,
                category="equipment",
                subcategory="workstations",
                amount_cents=to_cents(70000),
                vendor=_EQUIPMENT_VENDOR,
                allocated_client_id=None,
                is_recurring=False,
            )
        )
    if _in_period(_A2_LICENSE_DATE, period_start, period_end):
        expenses.append(
            _ExpenseData(
                date=_A2_LICENSE_DATE,
                category="software",
                subcategory="annual_license",
                amount_cents=to_cents(7300),
                vendor="VectorPro Licenses",
                allocated_client_id=None,
                is_recurring=False,
            )
        )
    if _in_period(_A7_DUPLICATE_DATE, period_start, period_end):
        expenses.append(
            _ExpenseData(
                date=_A7_DUPLICATE_DATE,
                category="accounting",
                subcategory="bookkeeping",
                amount_cents=to_cents(1800),
                vendor="Contábil Alfa",
                allocated_client_id=None,
                is_recurring=True,
            )
        )
    return expenses


def _revenue_by_month(period: Sequence[str], invoices: Sequence[_InvoiceData]) -> dict[str, Cents]:
    result = {month: Cents(0) for month in period}
    for invoice in invoices:
        month = month_of(invoice.issue_date)
        result[month] = Cents(int(result[month]) + int(invoice.amount_cents))
    return result


def _window_totals(
    month: str,
    prior_values: dict[str, tuple[int, int]],
    revenue: dict[str, Cents],
    payroll: dict[str, Cents],
) -> tuple[int, int]:
    revenue_total = 0
    payroll_total = 0
    for offset in range(1, 13):
        previous = add_months(month, -offset)
        if previous in revenue:
            revenue_total += int(revenue[previous])
            payroll_total += int(payroll[previous])
        else:
            prior_revenue, prior_payroll = prior_values[previous]
            revenue_total += prior_revenue
            payroll_total += prior_payroll
    return revenue_total, payroll_total


def _add_tax_expenses(
    expenses: list[_ExpenseData],
    period: Sequence[str],
    prior_rows: Sequence[PriorHistory],
    revenue: dict[str, Cents],
    payroll: dict[str, Cents],
) -> None:
    prior_values = {
        row.month: (int(row.gross_revenue_cents), int(row.payroll_cents)) for row in prior_rows
    }
    for month in period:
        next_month = add_months(month, 1)
        if next_month not in revenue:
            continue
        rbt12, payroll12 = _window_totals(month, prior_values, revenue, payroll)
        annex = annex_for(payroll12, rbt12)
        tax = monthly_tax(int(revenue[month]), rbt12, annex)
        year, mon = parse_month(next_month)
        expenses.append(
            _ExpenseData(
                date=date(year, mon, 20),
                category="taxes",
                subcategory="das",
                amount_cents=tax,
                vendor=_DAS_VENDOR,
                allocated_client_id=None,
                is_recurring=False,
            )
        )


def _build_balances(
    period: Sequence[str],
    expenses: list[_ExpenseData],
    invoices: Sequence[_InvoiceData],
    payroll: dict[str, Cents],
) -> list[BankBalance]:
    grouped: dict[str, list[_ExpenseData]] = {month: [] for month in period}
    for expense in expenses:
        grouped[month_of(expense.date)].append(expense)
    balances: list[BankBalance] = []
    balance = OPENING_BALANCE_CENTS
    for month in period:
        inflows = sum_cents(
            invoice.paid_amount_cents
            for invoice in invoices
            if invoice.paid_date is not None and month_of(invoice.paid_date) == month
        )
        outflows = sum_cents(expense.amount_cents for expense in grouped[month])
        before_distribution = Cents(
            int(balance) + int(inflows) - int(outflows) - int(payroll[month])
        )
        fixed_cost = Cents(
            int(payroll[month])
            + int(sum_cents(e.amount_cents for e in grouped[month] if e.is_recurring))
        )
        excess = int(before_distribution) - DISTRIBUTION_COVER * int(fixed_cost)
        distribution = 0
        if excess > 0:
            distribution = (
                int(excess) // int(DISTRIBUTION_STEP_CENTS) * int(DISTRIBUTION_STEP_CENTS)
            )
            if distribution > 0:
                distribution_expense = _ExpenseData(
                    date=last_day(month),
                    category="profit_distribution",
                    subcategory="partners",
                    amount_cents=Cents(distribution),
                    vendor=_DISTRIBUTION_VENDOR,
                    allocated_client_id=None,
                    is_recurring=False,
                )
                grouped[month].append(distribution_expense)
                expenses.append(distribution_expense)
        balance = Cents(int(before_distribution) - distribution)
        balances.append(BankBalance(date=last_day(month), balance_cents=balance))
    return balances


def _build_clients(contracts: Sequence[_ContractRecord], end_month: str) -> list[Client]:
    month_end = last_day(end_month)
    month_start = first_day(end_month)
    rows: list[Client] = []
    for client in CLIENTS:
        active = any(
            contract.client_id == client.client_id
            and contract.start <= month_end
            and (contract.end is None or contract.end >= month_start)
            for contract in contracts
        )
        rows.append(
            Client(
                client_id=client.client_id,
                name=client.name,
                segment=client.segment,
                since=client.since,
                status="active" if active else "churned",
            )
        )
    return rows


def _invoice_rows(invoices: Sequence[_InvoiceData]) -> tuple[Invoice, ...]:
    return tuple(
        Invoice(
            invoice_id=invoice.invoice_id,
            client_id=invoice.client_id,
            contract_id=invoice.contract_id,
            issue_date=invoice.issue_date,
            due_date=invoice.due_date,
            amount_cents=invoice.amount_cents,
            paid_date=invoice.paid_date,
            paid_amount_cents=Cents(int(invoice.paid_amount_cents)),
        )
        for invoice in sorted(invoices, key=lambda row: row.invoice_id)
    )


def _expense_rows(expenses: Sequence[_ExpenseData]) -> tuple[Expense, ...]:
    ordered = sorted(
        expenses,
        key=lambda expense: (
            expense.date,
            expense.category,
            expense.vendor,
            int(expense.amount_cents),
        ),
    )
    return tuple(
        Expense(
            expense_id=f"E{index:05d}",
            date=expense.date,
            category=expense.category,
            subcategory=expense.subcategory,
            amount_cents=expense.amount_cents,
            vendor=expense.vendor,
            allocated_client_id=expense.allocated_client_id,
            is_recurring=expense.is_recurring,
        )
        for index, expense in enumerate(ordered, start=1)
    )


def generate(seed: int = 42, months: int = 24, start_month: str = "2025-01") -> Dataset:
    """Generate a deterministic synthetic dataset for the requested period."""
    if months < 1:
        raise ValueError("months must be at least 1")
    parse_month(start_month)
    period = tuple(iter_months(start_month, months))
    end_month = period[-1]
    period_start = first_day(start_month)
    period_end = last_day(end_month)
    first_raise_year = _first_raise_year(start_month)
    rng = random.Random(seed)  # noqa: S311 - seeded generator for reproducible synthetic data, not security

    contracts = _build_contracts(rng, period_start)
    contract_rows = tuple(
        Contract(
            contract_id=contract.contract_id,
            client_id=contract.client_id,
            service_type=contract.service_type,
            monthly_fee_cents=contract.base_fee_cents,
            start=contract.start,
            end=contract.end,
            billing_day=contract.billing_day,
        )
        for contract in contracts
    )
    fees_by_month, active_by_month = _build_fees_and_active(contracts, period, first_raise_year)
    prior_rows = _build_prior_history(start_month)
    pro_labore_raise_active = start_month <= PRO_LABORE_RAISE_MONTH <= end_month
    payroll_rows, payroll_by_month = _build_payroll(
        period, active_by_month, first_raise_year, pro_labore_raise_active
    )
    invoices = _build_invoices(period, contracts, fees_by_month)
    expenses = _build_base_expenses(
        rng,
        period,
        active_by_month,
        period_start,
        period_end,
        first_raise_year=first_raise_year,
    )
    a6_payment_active = _in_period(_A6_PAYMENT_DATE, period_start, period_end)
    _assign_payments(rng, invoices, period_end, a6_payment_active)
    revenue = _revenue_by_month(period, invoices)
    _add_tax_expenses(expenses, period, prior_rows, revenue, payroll_by_month)
    bank_rows = _build_balances(period, expenses, invoices, payroll_by_month)

    metadata: dict[str, object] = {
        "company": dict(COMPANY),
        "seed": seed,
        "start_month": start_month,
        "end_month": end_month,
        "months": months,
        "opening_balance_cents": int(OPENING_BALANCE_CENTS),
    }
    return Dataset(
        clients=tuple(_build_clients(contracts, end_month)),
        contracts=contract_rows,
        invoices=_invoice_rows(invoices),
        expenses=_expense_rows(expenses),
        payroll=tuple(payroll_rows),
        bank_balance=tuple(bank_rows),
        prior_history=tuple(prior_rows),
        metadata=metadata,
    )


def write_dataset(dataset: Dataset, out_dir: Path) -> str:
    """Write all tables and metadata; return the SHA-256-based data version."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows_by_table: dict[str, Sequence[BaseModel]] = {
        "clients": dataset.clients,
        "contracts": dataset.contracts,
        "invoices": dataset.invoices,
        "expenses": dataset.expenses,
        "payroll": dataset.payroll,
        "bank_balance": dataset.bank_balance,
        "prior_history": dataset.prior_history,
    }
    csv_chunks: list[bytes] = []
    for table in TABLES:
        path = out_dir / f"{table}.csv"
        write_csv(path, table, rows_by_table[table])
        csv_chunks.append(path.read_bytes())
    data_version = hashlib.sha256(b"".join(csv_chunks)).hexdigest()[:12]
    metadata = dict(dataset.metadata)
    metadata["data_version"] = data_version
    payload = json.dumps(metadata, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    (out_dir / "metadata.json").write_text(payload, encoding="utf-8", newline="\n")
    return data_version
