"""Income statement (DRE) analytics: accrual revenue, Simples tax and operating result."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from pme_finance_mcp.analytics.common import (
    NON_OPERATING_CATEGORIES,
    payroll_cost_by_month,
    require_range,
    tax_by_month,
)
from pme_finance_mcp.models import AnalyticsResult, Money, money, pct

GroupBy = Literal["month", "total"]


class IncomeStatementRow(BaseModel):
    """One month of the income statement, or a single row totalling the whole range."""

    model_config = ConfigDict(frozen=True)

    period: str = Field(
        description="Month in YYYY-MM format, or 'total' when the whole range is aggregated."
    )
    gross_revenue: Money = Field(
        description="Accrual gross revenue: all invoices issued in the period, in cents and BRL."
    )
    simples_tax: Money = Field(
        description="Simples Nacional tax assessed on the period revenue, in cents and BRL."
    )
    net_revenue: Money = Field(
        description="Gross revenue minus Simples tax (net revenue), in cents and BRL."
    )
    cost_of_services: Money = Field(
        description=(
            "Direct cost of services: payroll cost plus contractor expenses, in cents and BRL."
        )
    )
    operating_expenses: Money = Field(
        description=(
            "Total operating expenses, excluding contractors, Simples tax and profit "
            "distributions, in cents and BRL."
        )
    )
    operating_expenses_by_category: dict[str, Money] = Field(
        description=(
            "Operating expenses by category, sorted by category name; contractor costs are "
            "reported in cost_of_services."
        )
    )
    operating_result: Money = Field(
        description=(
            "Net revenue minus cost of services and operating expenses; negative means a loss."
        )
    )
    operating_margin_pct: Decimal | None = Field(
        description=(
            "Operating result as a percentage of gross revenue, with 2 places rounded "
            "half-even; None when gross revenue is zero."
        )
    )
    annex: str | None = Field(
        description=(
            "Simples Nacional annex in force in the month ('III' or 'V'); None for the total row."
        )
    )


class IncomeStatement(AnalyticsResult):
    """Income statement for an inclusive range of months."""

    start: str = Field(description="First month of the range, in YYYY-MM format.")
    end: str = Field(description="Last month of the range, in YYYY-MM format.")
    group_by: GroupBy = Field(
        description="Whether rows are broken down by month or aggregated into one total row."
    )
    rows: list[IncomeStatementRow] = Field(
        description="Income statement rows in ascending month order, or the single total row."
    )


def income_statement(
    conn: duckdb.DuckDBPyConnection,
    start: str,
    end: str,
    group_by: GroupBy = "total",
) -> IncomeStatement:
    """Compute the income statement month by month, or as one row for the whole range."""
    months = require_range(conn, start, end)
    taxes = tax_by_month(conn)
    payroll = payroll_cost_by_month(conn)

    revenue: dict[str, int] = {}
    for month, cents in conn.execute(
        """
        SELECT strftime(issue_date, '%Y-%m'), SUM(amount_cents)
        FROM invoices
        WHERE strftime(issue_date, '%Y-%m') BETWEEN ? AND ?
        GROUP BY 1
        """,
        [start, end],
    ).fetchall():
        revenue[str(month)] = int(cents)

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

    rows: list[IncomeStatementRow] = []
    category_totals: dict[str, int] = {}
    for month in months:
        gross = revenue.get(month, 0)
        tax = taxes[month].tax
        contractors = 0
        operating_by_category: dict[str, int] = {}
        for category, cents in expenses.get(month, {}).items():
            if category == "contractors":
                contractors += cents
            elif category not in NON_OPERATING_CATEGORIES:
                operating_by_category[category] = cents
                category_totals[category] = category_totals.get(category, 0) + cents
        operating = sum(operating_by_category.values())
        cost_of_services = payroll.get(month, 0) + contractors
        result = gross - tax - cost_of_services - operating
        rows.append(
            IncomeStatementRow(
                period=month,
                gross_revenue=money(gross),
                simples_tax=money(tax),
                net_revenue=money(gross - tax),
                cost_of_services=money(cost_of_services),
                operating_expenses=money(operating),
                operating_expenses_by_category={
                    category: money(cents)
                    for category, cents in sorted(operating_by_category.items())
                },
                operating_result=money(result),
                operating_margin_pct=pct(result, gross),
                annex=taxes[month].annex,
            )
        )

    if group_by == "month":
        return IncomeStatement(start=start, end=end, group_by=group_by, rows=rows)

    gross_total = sum(row.gross_revenue.cents for row in rows)
    tax_total = sum(row.simples_tax.cents for row in rows)
    result_total = sum(row.operating_result.cents for row in rows)
    total_row = IncomeStatementRow(
        period="total",
        gross_revenue=money(gross_total),
        simples_tax=money(tax_total),
        net_revenue=money(gross_total - tax_total),
        cost_of_services=money(sum(row.cost_of_services.cents for row in rows)),
        operating_expenses=money(sum(row.operating_expenses.cents for row in rows)),
        operating_expenses_by_category={
            category: money(cents) for category, cents in sorted(category_totals.items())
        },
        operating_result=money(result_total),
        operating_margin_pct=pct(result_total, gross_total),
        annex=None,
    )
    return IncomeStatement(start=start, end=end, group_by=group_by, rows=[total_row])
