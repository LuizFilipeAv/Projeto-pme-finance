"""Shared queries and series used by several analytics modules."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import duckdb

from pme_finance_mcp.models import PeriodOutOfRangeError
from pme_finance_mcp.periods import add_months, month_range, parse_month
from pme_finance_mcp.tax.simples import Annex, annex_for, monthly_tax

FIXED_COST_WINDOW = 3
FATOR_R_WINDOW = 12
NON_OPERATING_CATEGORIES = ("taxes", "profit_distribution")


def available_months(conn: duckdb.DuckDBPyConnection) -> list[str]:
    """Months covered by the dataset (one bank_balance row per month), ascending."""
    rows = conn.execute(
        "SELECT strftime(date, '%Y-%m') AS month FROM bank_balance ORDER BY date"
    ).fetchall()
    return [str(row[0]) for row in rows]


def require_range(conn: duckdb.DuckDBPyConnection, start: str, end: str) -> list[str]:
    """Validate an inclusive `YYYY-MM` range against the data and return its months."""
    parse_month(start)
    parse_month(end)
    months = available_months(conn)
    if not months:
        raise PeriodOutOfRangeError("the dataset has no months")
    for month in (start, end):
        if month not in months:
            raise PeriodOutOfRangeError(
                f"month {month} is outside the available data ({months[0]} to {months[-1]})"
            )
    if start > end:
        raise PeriodOutOfRangeError(f"start {start} is after end {end}")
    return month_range(start, end)


def require_month(conn: duckdb.DuckDBPyConnection, month: str) -> str:
    require_range(conn, month, month)
    return month


def revenue_by_month(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Gross revenue (accrual) per month, including the prior_history months."""
    rows = conn.execute(
        """
        SELECT strftime(issue_date, '%Y-%m') AS month, SUM(amount_cents)
        FROM invoices GROUP BY 1
        UNION ALL
        SELECT month, gross_revenue_cents FROM prior_history
        """
    ).fetchall()
    return {str(month): int(total) for month, total in rows}


def payroll_by_month(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Fator R payroll (salaries + charges + pro-labore) per month, including prior_history."""
    rows = conn.execute(
        """
        SELECT month, SUM(gross_salary_cents + employer_charges_cents + pro_labore_cents)
        FROM payroll GROUP BY 1
        UNION ALL
        SELECT month, payroll_cents FROM prior_history
        """
    ).fetchall()
    return {str(month): int(total) for month, total in rows}


@dataclass(frozen=True)
class TaxMonth:
    """Simples Nacional assessment of one month. Amounts in cents."""

    month: str
    revenue: int
    rbt12: int
    payroll12: int
    annex: Annex
    tax: int


def trailing_sum(series: Mapping[str, int], month: str, window: int) -> int:
    """Sum of `series` over the `window` months before `month` (missing months count as 0)."""
    return sum(series.get(add_months(month, -offset), 0) for offset in range(1, window + 1))


def tax_timeline(
    revenue: Mapping[str, int], payroll: Mapping[str, int], months: Sequence[str]
) -> dict[str, TaxMonth]:
    """Assess the Simples tax of each month from revenue and payroll series."""
    result: dict[str, TaxMonth] = {}
    for month in months:
        rbt12 = trailing_sum(revenue, month, FATOR_R_WINDOW)
        payroll12 = trailing_sum(payroll, month, FATOR_R_WINDOW)
        annex = annex_for(payroll12, rbt12)
        month_revenue = revenue.get(month, 0)
        result[month] = TaxMonth(
            month=month,
            revenue=month_revenue,
            rbt12=rbt12,
            payroll12=payroll12,
            annex=annex,
            tax=monthly_tax(month_revenue, rbt12, annex),
        )
    return result


def tax_by_month(conn: duckdb.DuckDBPyConnection) -> dict[str, TaxMonth]:
    """Simples assessment of every month in the dataset."""
    return tax_timeline(revenue_by_month(conn), payroll_by_month(conn), available_months(conn))


def payroll_cost_by_month(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Total payroll cost per dataset month (same components as the Fator R payroll)."""
    rows = conn.execute(
        """
        SELECT month, SUM(gross_salary_cents + employer_charges_cents + pro_labore_cents)
        FROM payroll GROUP BY 1
        """
    ).fetchall()
    return {str(month): int(total) for month, total in rows}


def fixed_cost_by_month(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Payroll cost + recurring expenses per dataset month."""
    fixed = payroll_cost_by_month(conn)
    rows = conn.execute(
        """
        SELECT strftime(date, '%Y-%m'), SUM(amount_cents)
        FROM expenses WHERE is_recurring GROUP BY 1
        """
    ).fetchall()
    for month, total in rows:
        fixed[str(month)] = fixed.get(str(month), 0) + int(total)
    return fixed
