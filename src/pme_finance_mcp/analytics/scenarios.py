"""What-if simulation: recompute the income statement of a range with hypothetical changes."""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from pme_finance_mcp.analytics.common import (
    NON_OPERATING_CATEGORIES,
    payroll_by_month,
    payroll_cost_by_month,
    require_range,
    revenue_by_month,
    tax_timeline,
)
from pme_finance_mcp.models import (
    AnalyticsResult,
    Money,
    NotFoundError,
    money,
    pct,
    pct_from_fraction,
)
from pme_finance_mcp.tax.simples import Annex, fator_r

COST_OF_SERVICES_CATEGORY = "contractors"


class CategoryCut(BaseModel):
    model_config = ConfigDict(frozen=True)

    category: str = Field(description="Operating expense category, e.g. software or rent.")
    pct: Decimal = Field(gt=0, le=100, description="Reduction in percent (10 = cut 10%).")


class ScenarioChanges(BaseModel):
    """Hypothetical changes applied to every month of the range. All are optional."""

    model_config = ConfigDict(frozen=True)

    price_change_pct: Decimal | None = Field(
        default=None, ge=-90, le=200, description="Change of every invoice, in percent (5 = +5%)."
    )
    drop_client_id: str | None = Field(
        default=None, description="Remove this client's revenue and its direct expenses."
    )
    add_payroll_cents: int | None = Field(
        default=None, description="Extra monthly payroll in cents (counts for the Fator R)."
    )
    cut_expense_category: CategoryCut | None = None


class ScenarioTotals(BaseModel):
    model_config = ConfigDict(frozen=True)

    gross_revenue: Money
    simples_tax: Money
    cost_of_services: Money
    operating_expenses: Money
    operating_result: Money
    operating_margin_pct: Decimal | None
    last_month_fator_r_pct: Decimal | None
    last_month_annex: Annex


class ScenarioResult(AnalyticsResult):
    start: str
    end: str
    changes: ScenarioChanges
    base: ScenarioTotals
    simulated: ScenarioTotals
    result_difference: Money = Field(description="Simulated minus base operating result.")
    cash_difference: Money = Field(
        description="Simulated minus base cash generation (equal to the result difference)."
    )
    assumptions: list[str]


ASSUMPTIONS = [
    "Accrual equals cash: the cash difference equals the operating result difference.",
    "Dropping a client removes its revenue and direct expenses; payroll is unchanged.",
    "Price changes apply to the monthly revenue total, rounded half-even to the cent.",
    "Simples tax is recomputed month by month with the simulated RBT12 and payroll.",
]


def simulate_scenario(
    conn: duckdb.DuckDBPyConnection, start: str, end: str, changes: ScenarioChanges
) -> ScenarioResult:
    """Compare the income statement of [start, end] with and without `changes`."""
    months = require_range(conn, start, end)
    _validate(conn, changes)

    revenue = revenue_by_month(conn)
    payroll = payroll_by_month(conn)
    payroll_cost = payroll_cost_by_month(conn)
    expenses = _expenses_by_month_category(conn)
    client_revenue, client_expenses = _client_series(conn, changes.drop_client_id)

    sim_revenue = dict(revenue)
    sim_payroll = dict(payroll)
    sim_payroll_cost = dict(payroll_cost)
    sim_expenses = {month: dict(cats) for month, cats in expenses.items()}
    for month in months:
        month_revenue = revenue.get(month, 0) - client_revenue.get(month, 0)
        if changes.price_change_pct is not None:
            factor = 1 + changes.price_change_pct / 100
            month_revenue = _round(Decimal(month_revenue) * factor)
        sim_revenue[month] = month_revenue
        if changes.add_payroll_cents:
            sim_payroll[month] = payroll.get(month, 0) + changes.add_payroll_cents
            sim_payroll_cost[month] = payroll_cost.get(month, 0) + changes.add_payroll_cents
        cats = sim_expenses.setdefault(month, {})
        for category, amount in client_expenses.get(month, {}).items():
            cats[category] = cats.get(category, 0) - amount
        cut = changes.cut_expense_category
        if cut is not None and cut.category in cats:
            cats[cut.category] = _round(Decimal(cats[cut.category]) * (1 - cut.pct / 100))

    base = _totals(months, revenue, payroll, payroll_cost, expenses)
    simulated = _totals(months, sim_revenue, sim_payroll, sim_payroll_cost, sim_expenses)
    difference = simulated.operating_result.cents - base.operating_result.cents
    return ScenarioResult(
        start=start,
        end=end,
        changes=changes,
        base=base,
        simulated=simulated,
        result_difference=money(difference),
        cash_difference=money(difference),
        assumptions=ASSUMPTIONS,
    )


def _validate(conn: duckdb.DuckDBPyConnection, changes: ScenarioChanges) -> None:
    if changes.drop_client_id is not None:
        found = conn.execute(
            "SELECT 1 FROM clients WHERE client_id = ?", [changes.drop_client_id]
        ).fetchone()
        if found is None:
            raise NotFoundError(f"client {changes.drop_client_id!r} does not exist")
    cut = changes.cut_expense_category
    if cut is not None:
        rows = conn.execute("SELECT DISTINCT category FROM expenses ORDER BY 1").fetchall()
        operating = [str(r[0]) for r in rows if r[0] not in NON_OPERATING_CATEGORIES]
        if cut.category not in operating:
            raise NotFoundError(
                f"unknown operating category {cut.category!r}; available: {', '.join(operating)}"
            )


def _expenses_by_month_category(conn: duckdb.DuckDBPyConnection) -> dict[str, dict[str, int]]:
    rows = conn.execute(
        """
        SELECT strftime(date, '%Y-%m'), category, SUM(amount_cents)
        FROM expenses WHERE category NOT IN ('taxes', 'profit_distribution')
        GROUP BY 1, 2
        """
    ).fetchall()
    result: dict[str, dict[str, int]] = {}
    for month, category, total in rows:
        result.setdefault(str(month), {})[str(category)] = int(total)
    return result


def _client_series(
    conn: duckdb.DuckDBPyConnection, client_id: str | None
) -> tuple[dict[str, int], dict[str, dict[str, int]]]:
    if client_id is None:
        return {}, {}
    revenue_rows = conn.execute(
        """
        SELECT strftime(issue_date, '%Y-%m'), SUM(amount_cents)
        FROM invoices WHERE client_id = ? GROUP BY 1
        """,
        [client_id],
    ).fetchall()
    expense_rows = conn.execute(
        """
        SELECT strftime(date, '%Y-%m'), category, SUM(amount_cents)
        FROM expenses
        WHERE allocated_client_id = ? AND category NOT IN ('taxes', 'profit_distribution')
        GROUP BY 1, 2
        """,
        [client_id],
    ).fetchall()
    expenses: dict[str, dict[str, int]] = {}
    for month, category, total in expense_rows:
        expenses.setdefault(str(month), {})[str(category)] = int(total)
    return {str(m): int(t) for m, t in revenue_rows}, expenses


def _totals(
    months: list[str],
    revenue: dict[str, int],
    payroll: dict[str, int],
    payroll_cost: dict[str, int],
    expenses: dict[str, dict[str, int]],
) -> ScenarioTotals:
    timeline = tax_timeline(revenue, payroll, months)
    gross = sum(revenue.get(m, 0) for m in months)
    tax = sum(timeline[m].tax for m in months)
    contractors = sum(expenses.get(m, {}).get(COST_OF_SERVICES_CATEGORY, 0) for m in months)
    cost_of_services = sum(payroll_cost.get(m, 0) for m in months) + contractors
    operating = sum(sum(expenses.get(m, {}).values()) for m in months) - contractors
    result = gross - tax - cost_of_services - operating
    last = timeline[months[-1]]
    ratio = fator_r(last.payroll12, last.rbt12)
    return ScenarioTotals(
        gross_revenue=money(gross),
        simples_tax=money(tax),
        cost_of_services=money(cost_of_services),
        operating_expenses=money(operating),
        operating_result=money(result),
        operating_margin_pct=pct(result, gross),
        last_month_fator_r_pct=None if ratio is None else pct_from_fraction(ratio),
        last_month_annex=last.annex,
    )


def _round(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_EVEN))
