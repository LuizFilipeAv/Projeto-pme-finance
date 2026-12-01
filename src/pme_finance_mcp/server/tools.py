"""MCP tools: thin adapters over analytics/. Descriptions are written for the model."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

import duckdb
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from pme_finance_mcp.analytics import anomalies as anomalies_module
from pme_finance_mcp.analytics import scenarios as scenarios_module
from pme_finance_mcp.analytics.anomalies import Anomalies
from pme_finance_mcp.analytics.cashflow import CashFlow, cash_flow
from pme_finance_mcp.analytics.clients import MarginByClient, margin_by_client
from pme_finance_mcp.analytics.dre import IncomeStatement, income_statement
from pme_finance_mcp.analytics.expenses import ExpenseBreakdown, expense_breakdown
from pme_finance_mcp.analytics.fator_r import FatorRReport, fator_r_report
from pme_finance_mcp.analytics.overview import AvailablePeriods, available_periods
from pme_finance_mcp.analytics.receivables import ReceivablesAging, receivables_aging
from pme_finance_mcp.analytics.scenarios import (
    CategoryCut,
    ScenarioChanges,
    ScenarioResult,
)
from pme_finance_mcp.money import to_cents
from pme_finance_mcp.server.runtime import Dataset

Month = Annotated[str, Field(description="Month in YYYY-MM format, e.g. 2026-03.")]
StartMonth = Annotated[str, Field(description="First month of the range, YYYY-MM (inclusive).")]
EndMonth = Annotated[str, Field(description="Last month of the range, YYYY-MM (inclusive).")]

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)


def register_tools(server: MCPServer, dataset: Dataset) -> None:
    @server.tool(annotations=READ_ONLY)
    def list_available_periods() -> AvailablePeriods:
        """List the months covered by the data, the client ids and the expense categories.

        Use it first when you do not know which months exist or need a client_id or category
        for another tool. It returns no financial figures.
        """
        return dataset.run("list_available_periods", {}, available_periods)

    @server.tool(annotations=READ_ONLY)
    def get_income_statement(
        start: StartMonth,
        end: EndMonth,
        group_by: Annotated[
            Literal["month", "total"],
            Field(description="'total' for one row for the range, 'month' for one row per month."),
        ] = "total",
    ) -> IncomeStatement:
        """Income statement (DRE) on accrual basis: gross revenue, Simples Nacional tax, net
        revenue, cost of services (payroll + contractors), operating expenses by category,
        operating result and margin %.

        Use for revenue, profit, margin or cost questions about a month or a range. Do not use
        for cash in the bank (use get_cash_flow) or for one client (use get_margin_by_client).
        """
        params = {"start": start, "end": end, "group_by": group_by}
        return dataset.run(
            "get_income_statement", params, lambda c: income_statement(c, start, end, group_by)
        )

    @server.tool(annotations=READ_ONLY)
    def get_cash_flow(start: StartMonth, end: EndMonth) -> CashFlow:
        """Monthly cash flow: opening balance, cash received, payments (payroll, operating, taxes,
        partner distributions), closing bank balance and runway in months (closing balance /
        mean fixed monthly cost of the last 3 months). Lists months with runway below 1.

        Use for cash, bank balance, liquidity or runway questions. Revenue/profit questions
        belong to get_income_statement (cash and accrual differ).
        """
        params = {"start": start, "end": end}
        return dataset.run("get_cash_flow", params, lambda c: cash_flow(c, start, end))

    @server.tool(annotations=READ_ONLY)
    def get_margin_by_client(
        start: StartMonth,
        end: EndMonth,
        top_n: Annotated[
            int, Field(ge=1, le=50, description="How many clients to list, by revenue.")
        ] = 10,
    ) -> MarginByClient:
        """Profitability per client: revenue, allocated cost (team hours x cost per hour +
        expenses allocated to the client), margin in R$ and %, and share of total revenue.
        Also flags revenue concentration (one client above 30%) and lists every client with a
        negative margin even when top_n truncates the table.

        Use for "which client is (un)profitable", "client dependency" or "concentration" questions.
        Margins are before Simples tax.
        """
        params = {"start": start, "end": end, "top_n": top_n}
        return dataset.run(
            "get_margin_by_client", params, lambda c: margin_by_client(c, start, end, top_n)
        )

    @server.tool(annotations=READ_ONLY)
    def get_receivables_aging(
        as_of: Annotated[
            str | None,
            Field(description="Date YYYY-MM-DD. Defaults to the last day of the data."),
        ] = None,
    ) -> ReceivablesAging:
        """Open (unpaid) invoices at a date, bucketed by days overdue: not due, 1-30, 31-60,
        61-90 and over 90 days, in total and per client, with the overdue invoice ids.

        Use for late payments, default (inadimplencia), accounts receivable or "who owes us".
        """
        params = {"as_of": as_of}
        day = date.fromisoformat(as_of) if as_of else None
        return dataset.run("get_receivables_aging", params, lambda c: receivables_aging(c, day))

    @server.tool(annotations=READ_ONLY)
    def get_expense_breakdown(
        period: Month,
        compare_to: Annotated[
            str | None,
            Field(description="Month to compare with, YYYY-MM. Defaults to the previous month."),
        ] = None,
    ) -> ExpenseBreakdown:
        """Operating expenses of one month by category, compared with another month: amount,
        comparison amount and change in R$ and %. Excludes taxes and partner distributions.

        Use for "where did we spend", "what grew" questions about one month. For unusual
        movements across many months use detect_anomalies.
        """
        params = {"period": period, "compare_to": compare_to}
        return dataset.run(
            "get_expense_breakdown", params, lambda c: expense_breakdown(c, period, compare_to)
        )

    @server.tool(annotations=READ_ONLY)
    def detect_anomalies(
        start: StartMonth,
        end: EndMonth,
        sensitivity: Annotated[
            Literal["low", "medium", "high"],
            Field(description="'high' reports smaller deviations; 'low' only the largest."),
        ] = "medium",
    ) -> Anomalies:
        """Scan a range for problems: expense spikes per category (vs. the 6-month mean),
        possible duplicate payments (same vendor and amount within 3 days), revenue
        concentration, clients with negative margin, months with runway below 1 and clients
        with several invoices over 30 days late. Each anomaly has severity, impact in R$ and
        the evidence numbers.

        Use for open questions such as "anything wrong?", "what should I worry about?" or audits.
        """
        params = {"start": start, "end": end, "sensitivity": sensitivity}
        return dataset.run(
            "detect_anomalies",
            params,
            lambda c: anomalies_module.detect_anomalies(c, start, end, sensitivity),
        )

    @server.tool(annotations=READ_ONLY)
    def compute_fator_r(reference_month: Month) -> FatorRReport:
        """Simples Nacional Fator R for a month: payroll of the previous 12 months / revenue of
        the previous 12 months (RBT12). At 28% or more the company is taxed under Anexo III,
        otherwise Anexo V. Returns the effective rate, the tax of the month, the tax under the
        other annex and the difference in R$, the extra payroll needed to reach 28%, and the
        annex of every month with the months where it changed.

        Use for Fator R, annex (anexo III/V), Simples tax or "when did the annex change" questions.
        """
        params = {"reference_month": reference_month}
        return dataset.run("compute_fator_r", params, lambda c: fator_r_report(c, reference_month))

    @server.tool(annotations=READ_ONLY)
    def simulate_scenario(
        *,
        start: StartMonth,
        end: EndMonth,
        price_change_pct: Annotated[
            Decimal | None, Field(description="Change of all prices in percent, e.g. 5 or -10.")
        ] = None,
        drop_client_id: Annotated[
            str | None, Field(description="Client id to remove (revenue and direct expenses).")
        ] = None,
        add_monthly_payroll_reais: Annotated[
            Decimal | None, Field(description="Extra payroll per month in reais, e.g. 5000.")
        ] = None,
        cut_expense_category: Annotated[
            str | None, Field(description="Operating expense category to cut, e.g. software.")
        ] = None,
        cut_expense_pct: Annotated[
            Decimal | None, Field(description="Cut of that category in percent, e.g. 20.")
        ] = None,
    ) -> ScenarioResult:
        """What-if simulation over a range: recomputes revenue, Simples tax (the annex may change),
        costs and operating result with the given changes and compares them with the actual
        numbers. Changes: price change %, losing a client, hiring (extra monthly payroll) and
        cutting an expense category.

        Use for "what if" questions. Not a forecast: it replays past months with the changes.
        """
        params = {
            "start": start,
            "end": end,
            "price_change_pct": None if price_change_pct is None else str(price_change_pct),
            "drop_client_id": drop_client_id,
            "add_monthly_payroll_reais": (
                None if add_monthly_payroll_reais is None else str(add_monthly_payroll_reais)
            ),
            "cut_expense_category": cut_expense_category,
            "cut_expense_pct": None if cut_expense_pct is None else str(cut_expense_pct),
        }

        def run(conn: duckdb.DuckDBPyConnection) -> ScenarioResult:
            cut = None
            if cut_expense_category is not None:
                if cut_expense_pct is None:
                    raise ValueError("cut_expense_pct is required with cut_expense_category")
                cut = CategoryCut(category=cut_expense_category, pct=cut_expense_pct)
            changes = ScenarioChanges(
                price_change_pct=price_change_pct,
                drop_client_id=drop_client_id,
                add_payroll_cents=(
                    None
                    if add_monthly_payroll_reais is None
                    else int(to_cents(add_monthly_payroll_reais))
                ),
                cut_expense_category=cut,
            )
            return scenarios_module.simulate_scenario(conn, start, end, changes)

        return dataset.run("simulate_scenario", params, run)
