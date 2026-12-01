"""Cash flow analytics: cash inflows and outflows, closing balances and runway."""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from pme_finance_mcp.analytics.common import (
    NON_OPERATING_CATEGORIES,
    fixed_cost_by_month,
    payroll_cost_by_month,
    require_range,
)
from pme_finance_mcp.models import AnalyticsResult, Money, money
from pme_finance_mcp.periods import add_months

_TWO_PLACES = Decimal("0.01")
_ONE_CENT = Decimal(1)


class CashFlowMonth(BaseModel):
    """Cash movements and runway of one month."""

    model_config = ConfigDict(frozen=True)

    month: str = Field(description="Month in YYYY-MM format.")
    opening_balance: Money = Field(
        description="Bank balance at the start of the month, in cents and BRL."
    )
    inflows: Money = Field(description="Invoice payments received in the month, in cents and BRL.")
    payroll_outflow: Money = Field(
        description=(
            "Payroll paid in the month (salaries, charges and pro-labore), in cents and BRL."
        )
    )
    operating_outflow: Money = Field(
        description=(
            "Operating expenses paid in the month; excludes Simples taxes and partner "
            "profit distributions, in cents and BRL."
        )
    )
    tax_outflow: Money = Field(
        description="Simples Nacional tax payments in the month, in cents and BRL."
    )
    distribution_outflow: Money = Field(
        description="Partner profit distributions paid in the month, in cents and BRL."
    )
    total_outflows: Money = Field(
        description="Payroll, operating, tax and distribution outflows combined, in cents and BRL."
    )
    net_flow: Money = Field(
        description="Inflows minus total outflows; negative means cash was consumed."
    )
    closing_balance: Money = Field(
        description="Bank balance at the end of the month, from bank_balance, in cents and BRL."
    )
    fixed_cost_avg_3m: Money = Field(
        description=(
            "Mean fixed monthly cost of this month and the two previous months present in "
            "the data, rounded half-even to the cent; payroll plus recurring expenses."
        )
    )
    runway_months: Decimal | None = Field(
        description=(
            "Closing balance divided by the 3-month mean fixed cost, with 2 places rounded "
            "half-even; None when the mean fixed cost is zero (unlimited runway)."
        )
    )


class CashFlow(AnalyticsResult):
    """Cash flow summary over an inclusive range of months."""

    start: str = Field(description="First month of the range, in YYYY-MM format.")
    end: str = Field(description="Last month of the range, in YYYY-MM format.")
    months: list[CashFlowMonth] = Field(
        description="Monthly cash flow rows in ascending month order."
    )
    total_inflows: Money = Field(
        description="Sum of invoice payments received in the range, in cents and BRL."
    )
    total_outflows: Money = Field(
        description="Sum of all cash outflows in the range, in cents and BRL."
    )
    lowest_runway_month: str | None = Field(
        description="Month with the smallest computable runway, or None when none is computable."
    )
    months_below_one_month_runway: list[str] = Field(
        description=(
            "Months whose runway is below one month, in ascending order; months with no "
            "computable runway are excluded."
        )
    )


def _opening_balance_metadata(conn: duckdb.DuckDBPyConnection) -> int | None:
    row = conn.execute("SELECT value FROM metadata WHERE key = 'opening_balance_cents'").fetchone()
    return int(row[0]) if row is not None else None


def _mean_fixed_cost(total: int, count: int) -> int:
    return int((Decimal(total) / Decimal(count)).quantize(_ONE_CENT, rounding=ROUND_HALF_EVEN))


def _runway(closing: int, fixed_cost_avg: int) -> Decimal | None:
    if fixed_cost_avg == 0:
        return None
    return (Decimal(closing) / Decimal(fixed_cost_avg)).quantize(
        _TWO_PLACES, rounding=ROUND_HALF_EVEN
    )


def cash_flow(conn: duckdb.DuckDBPyConnection, start: str, end: str) -> CashFlow:
    """Compute cash inflows, outflows and runway for every month in an inclusive range."""
    months = require_range(conn, start, end)
    balances = {
        str(month): int(cents)
        for month, cents in conn.execute(
            "SELECT strftime(date, '%Y-%m'), balance_cents FROM bank_balance"
        ).fetchall()
    }
    dataset_months = set(balances)
    first_dataset_month = min(balances) if balances else months[0]
    metadata_opening = _opening_balance_metadata(conn)
    payroll = payroll_cost_by_month(conn)
    fixed = fixed_cost_by_month(conn)

    inflows: dict[str, int] = {}
    for month, cents in conn.execute(
        """
        SELECT strftime(paid_date, '%Y-%m'), SUM(paid_amount_cents)
        FROM invoices
        WHERE paid_date IS NOT NULL AND strftime(paid_date, '%Y-%m') BETWEEN ? AND ?
        GROUP BY 1
        """,
        [start, end],
    ).fetchall():
        inflows[str(month)] = int(cents)

    expenses: dict[str, dict[str, int]] = {}
    for month, category, cents in conn.execute(
        """
        SELECT strftime(date, '%Y-%m'), category, SUM(amount_cents)
        FROM expenses
        WHERE strftime(date, '%Y-%m') BETWEEN ? AND ?
        GROUP BY 1, 2
        """,
        [start, end],
    ).fetchall():
        expenses.setdefault(str(month), {})[str(category)] = int(cents)

    rows: list[CashFlowMonth] = []
    for month in months:
        categories = expenses.get(month, {})
        operating = sum(
            cents
            for category, cents in categories.items()
            if category not in NON_OPERATING_CATEGORIES
        )
        tax = categories.get("taxes", 0)
        distribution = categories.get("profit_distribution", 0)
        payroll_outflow = payroll.get(month, 0)
        total_outflows = payroll_outflow + operating + tax + distribution
        inflow = inflows.get(month, 0)
        net_flow = inflow - total_outflows
        closing = balances[month]
        if month == first_dataset_month:
            opening = metadata_opening if metadata_opening is not None else closing - net_flow
        else:
            opening = balances.get(add_months(month, -1), closing - net_flow)

        window = [
            candidate
            for candidate in (month, add_months(month, -1), add_months(month, -2))
            if candidate in dataset_months
        ]
        fixed_avg = _mean_fixed_cost(
            sum(fixed.get(candidate, 0) for candidate in window), len(window)
        )
        rows.append(
            CashFlowMonth(
                month=month,
                opening_balance=money(opening),
                inflows=money(inflow),
                payroll_outflow=money(payroll_outflow),
                operating_outflow=money(operating),
                tax_outflow=money(tax),
                distribution_outflow=money(distribution),
                total_outflows=money(total_outflows),
                net_flow=money(net_flow),
                closing_balance=money(closing),
                fixed_cost_avg_3m=money(fixed_avg),
                runway_months=_runway(closing, fixed_avg),
            )
        )

    with_runway = [row for row in rows if row.runway_months is not None]
    lowest = (
        min(
            with_runway,
            key=lambda row: row.runway_months if row.runway_months is not None else Decimal(0),
        ).month
        if with_runway
        else None
    )
    return CashFlow(
        start=start,
        end=end,
        months=rows,
        total_inflows=money(sum(row.inflows.cents for row in rows)),
        total_outflows=money(sum(row.total_outflows.cents for row in rows)),
        lowest_runway_month=lowest,
        months_below_one_month_runway=[
            row.month for row in rows if row.runway_months is not None and row.runway_months < 1
        ],
    )
