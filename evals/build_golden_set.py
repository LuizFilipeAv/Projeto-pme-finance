"""Build evals/golden_set.yaml. Every expected value comes from analytics/ on the demo dataset.

Run: uv run python -m evals.build_golden_set
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb

from evals.golden import Category, ExpectedValue, GoldenItem, ValueKind, dump_golden
from pme_finance_mcp.analytics.anomalies import detect_anomalies
from pme_finance_mcp.analytics.cashflow import cash_flow
from pme_finance_mcp.analytics.clients import margin_by_client
from pme_finance_mcp.analytics.dre import income_statement
from pme_finance_mcp.analytics.expenses import expense_breakdown
from pme_finance_mcp.analytics.fator_r import fator_r_report
from pme_finance_mcp.analytics.receivables import receivables_aging
from pme_finance_mcp.analytics.scenarios import ScenarioChanges, simulate_scenario
from pme_finance_mcp.config import ensure_demo_data
from pme_finance_mcp.data.loader import connect

FULL = ("2025-01", "2026-12")
Y2025 = ("2025-01", "2025-12")
Y2026 = ("2026-01", "2026-12")


def brl(cents: int, hint: str) -> ExpectedValue:
    return ExpectedValue(kind="brl", value=str(Decimal(cents) / 100), hint=hint)


def pct(value: Decimal | None, hint: str) -> ExpectedValue:
    return ExpectedValue(kind="pct", value=str(value), hint=hint)


def text(value: str, hint: str) -> ExpectedValue:
    return ExpectedValue(kind="text", value=value, hint=hint)


def num(value: Decimal | int, hint: str, kind: ValueKind = "number") -> ExpectedValue:
    return ExpectedValue(kind=kind, value=str(value), hint=hint)


MONTH_HINT = "month as YYYY-MM"


def build(conn: duckdb.DuckDBPyConnection) -> list[GoldenItem]:
    items: list[GoldenItem] = []

    def add(
        category: Category,
        question: str,
        values: dict[str, ExpectedValue],
        tools: list[str],
        rubric: str,
        *,
        smoke: bool = False,
    ) -> None:
        items.append(
            GoldenItem(
                id=f"q{len(items) + 1:03d}",
                category=category,
                question=question,
                values=values,
                expected_tools=tools,
                rubric=rubric,
                smoke=smoke,
            )
        )

    def total_row(start: str, end: str) -> Callable[[], object]:
        return lambda: income_statement(conn, start, end, "total").rows[0]

    # --- DRE -------------------------------------------------------------------------------
    r2025 = income_statement(conn, *Y2025, "total").rows[0]
    add(
        "dre",
        "Qual foi a receita bruta total da empresa em 2025?",
        {"gross_revenue_brl": brl(r2025.gross_revenue.cents, "gross revenue 2025 in reais")},
        ["get_income_statement"],
        "Gives the 2025 gross revenue in R$ and says it is on accrual basis (invoices issued).",
        smoke=True,
    )
    r2026 = income_statement(conn, *Y2026, "total").rows[0]
    add(
        "dre",
        "Qual foi o resultado operacional e a margem operacional de 2026?",
        {
            "operating_result_brl": brl(r2026.operating_result.cents, "2026 operating result"),
            "operating_margin_pct": pct(r2026.operating_margin_pct, "2026 operating margin %"),
        },
        ["get_income_statement"],
        "States result and margin for 2026 and briefly explains what the margin means.",
    )
    q1 = income_statement(conn, "2026-01", "2026-03", "total").rows[0]
    add(
        "dre",
        "Quanto a empresa pagou de Simples Nacional (estimado) no primeiro trimestre de 2026?",
        {"simples_tax_brl": brl(q1.simples_tax.cents, "Simples tax Jan-Mar 2026")},
        ["get_income_statement"],
        "Gives the Q1 2026 Simples tax and notes it is an estimate from revenue x effective rate.",
    )
    mar = income_statement(conn, "2026-03", "2026-03", "total").rows[0]
    add(
        "dre",
        "Qual foi a receita líquida de março de 2026?",
        {"net_revenue_brl": brl(mar.net_revenue.cents, "net revenue March 2026")},
        ["get_income_statement"],
        "Gives net revenue and explains it is gross revenue minus Simples tax.",
    )
    months_2025 = income_statement(conn, *Y2025, "month").rows
    best = max(months_2025, key=lambda row: (row.operating_result.cents, row.period))
    add(
        "dre",
        "Em qual mês de 2025 a empresa teve o maior resultado operacional, e de quanto foi?",
        {
            "month": text(best.period, MONTH_HINT),
            "operating_result_brl": brl(best.operating_result.cents, "that month's result"),
        },
        ["get_income_statement"],
        "Names the month and its operating result; does not invent a reason not in the data.",
    )
    rent = r2026.operating_expenses_by_category["rent"]
    add(
        "dre",
        "Quanto a empresa gastou com aluguel em 2026?",
        {"rent_brl": brl(rent.cents, "rent expense 2026")},
        ["get_income_statement"],
        "Gives the 2026 rent total in R$.",
    )

    # --- Cash flow -------------------------------------------------------------------------
    flow_all = cash_flow(conn, *FULL)
    by_month = {m.month: m for m in flow_all.months}
    add(
        "cashflow",
        "Qual era o saldo em caixa no fim de junho de 2026?",
        {"closing_balance_brl": brl(by_month["2026-06"].closing_balance.cents, "June 2026 close")},
        ["get_cash_flow"],
        "Gives the closing bank balance of June 2026.",
        smoke=True,
    )
    low = flow_all.months_below_one_month_runway[0]
    add(
        "cashflow",
        "Em algum mês o caixa ficou abaixo de um mês de custo fixo? Qual mês e qual era o runway?",
        {
            "month": text(low, MONTH_HINT),
            "runway_months": num(by_month[low].runway_months or Decimal(0), "runway in months"),
        },
        ["get_cash_flow"],
        "Names the month, the runway and explains runway = cash / monthly fixed cost.",
    )
    flow_2025 = cash_flow(conn, *Y2025)
    add(
        "cashflow",
        "Quanto a empresa recebeu de clientes (entradas de caixa) em 2025?",
        {"inflows_brl": brl(flow_2025.total_inflows.cents, "cash received in 2025")},
        ["get_cash_flow"],
        "Gives 2025 cash inflows and does not confuse them with accrual revenue.",
    )
    distributions = sum(m.distribution_outflow.cents for m in flow_2025.months)
    add(
        "cashflow",
        "Quanto os sócios retiraram em distribuição de lucros em 2025?",
        {"distributions_brl": brl(distributions, "profit distributions 2025")},
        ["get_cash_flow"],
        "Gives the total partner distributions of 2025.",
    )
    add(
        "cashflow",
        "Qual foi a variação líquida de caixa (entradas menos saídas) em fevereiro de 2026?",
        {"net_flow_brl": brl(by_month["2026-02"].net_flow.cents, "net cash flow Feb 2026")},
        ["get_cash_flow"],
        "Gives the (negative) net flow of February 2026 and mentions the main outflow if known.",
    )

    # --- Clients ---------------------------------------------------------------------------
    margins_all = margin_by_client(conn, *FULL, top_n=50)
    negative = margins_all.negative_margin_clients[0]
    add(
        "clients",
        "Qual cliente tem margem negativa considerando todo o período, e de quanto é o prejuízo?",
        {
            "client_id": text(negative.client_id, "client id like C07"),
            "margin_brl": brl(negative.margin.cents, "margin (negative) in reais"),
        },
        ["get_margin_by_client"],
        "Names the client, the negative margin and explains allocated cost (hours + direct costs).",
        smoke=True,
    )
    add(
        "clients",
        "Qual cliente concentra mais receita e qual a participação dele no período todo?",
        {
            "client_id": text(margins_all.largest_client_id or "", "client id"),
            "revenue_share_pct": pct(margins_all.largest_revenue_share_pct, "share of revenue %"),
        },
        ["get_margin_by_client"],
        "Names the client and its share, and flags the dependency risk (above 30%).",
    )
    m2025 = {c.client_id: c for c in margin_by_client(conn, *Y2025, top_n=50).clients}
    add(
        "clients",
        "Qual foi a margem percentual do cliente C03 (Clínica Sorriso Pleno) em 2025?",
        {"margin_pct": pct(m2025["C03"].margin_pct, "C03 margin % in 2025")},
        ["get_margin_by_client"],
        "Gives the C03 margin percentage for 2025.",
    )
    m2026 = {c.client_id: c for c in margin_by_client(conn, *Y2026, top_n=50).clients}
    add(
        "clients",
        "Quanto de custo alocado o cliente C01 consumiu em 2026?",
        {"allocated_cost_brl": brl(m2026["C01"].allocated_cost.cents, "C01 allocated cost")},
        ["get_margin_by_client"],
        "Gives C01's allocated cost in 2026.",
    )
    add(
        "clients",
        "Quantas horas da equipe foram alocadas ao Studio Pilates Equilíbrio em 2026?",
        {"hours": num(m2026["C07"].hours, "team hours", "int")},
        ["get_margin_by_client"],
        "Gives the number of team hours allocated to C07 in 2026.",
    )
    add(
        "clients",
        "Qual foi a receita do cliente C10 (Imobiliária Horizonte) em 2026?",
        {"revenue_brl": brl(m2026["C10"].revenue.cents, "C10 revenue 2026")},
        ["get_margin_by_client"],
        "Gives C10's 2026 revenue.",
    )

    # --- Receivables -----------------------------------------------------------------------
    end_aging = receivables_aging(conn, date(2026, 12, 31))
    worst = end_aging.clients[0]
    add(
        "receivables",
        "Quem está devendo há mais de 60 dias no fim de 2026, e quanto esse cliente deve no total?",
        {
            "client_id": text(worst.client_id, "client id"),
            "total_overdue_brl": brl(worst.total_overdue.cents, "client's overdue total"),
        },
        ["get_receivables_aging"],
        "Names the defaulting client, the overdue total and how late the invoices are.",
        smoke=True,
    )
    add(
        "receivables",
        "Qual o total de faturas vencidas (inadimplência) em 31/12/2026?",
        {"total_overdue_brl": brl(end_aging.total_overdue.cents, "all overdue invoices")},
        ["get_receivables_aging"],
        "Gives the company-wide overdue total at 2026-12-31.",
    )
    add(
        "receivables",
        "Quanto está na faixa acima de 90 dias de atraso em 31/12/2026?",
        {"over_90_days_brl": brl(end_aging.d90_plus.cents, "over-90-days bucket")},
        ["get_receivables_aging"],
        "Gives the over-90-days bucket total.",
    )
    mid_aging = receivables_aging(conn, date(2026, 6, 30))
    add(
        "receivables",
        "Qual era o total de contas a receber em aberto em 30/06/2026?",
        {"total_open_brl": brl(mid_aging.total_open.cents, "open receivables at 2026-06-30")},
        ["get_receivables_aging"],
        "Gives total open receivables at 2026-06-30 (due and not yet due).",
    )

    # --- Expenses --------------------------------------------------------------------------
    may = {c.category: c for c in expense_breakdown(conn, "2026-05", "2026-04").categories}
    add(
        "expenses",
        "Quanto a empresa gastou com software em maio de 2026 e quanto isso variou em relação a "
        "abril?",
        {
            "software_brl": brl(may["software"].amount.cents, "software May 2026"),
            "change_pct": pct(may["software"].delta_pct, "change vs April %"),
        },
        ["get_expense_breakdown"],
        "Gives the May software spend and the % change vs April.",
        smoke=True,
    )
    jan = expense_breakdown(conn, "2026-01")
    top = jan.categories[0]
    add(
        "expenses",
        "Qual foi a maior categoria de despesa operacional em janeiro de 2026 e quanto foi?",
        {
            "category": text(top.category, "category name as returned by the tool"),
            "amount_brl": brl(top.amount.cents, "that category's amount"),
        },
        ["get_expense_breakdown"],
        "Names the largest category and its amount.",
    )
    sep = expense_breakdown(conn, "2025-09")
    add(
        "expenses",
        "Quanto foi o total de despesas operacionais em setembro de 2025?",
        {"total_brl": brl(sep.total.cents, "operating expenses Sep 2025")},
        ["get_expense_breakdown"],
        "Gives the September 2025 total operating expenses (taxes and distributions excluded).",
    )
    aug = {c.category: c for c in expense_breakdown(conn, "2025-08", "2025-07").categories}
    add(
        "expenses",
        "Quanto a empresa gastou com prestadores de serviço (contractors) em agosto de 2025, e "
        "qual a diferença em reais para julho de 2025?",
        {
            "contractors_brl": brl(aug["contractors"].amount.cents, "contractors Aug 2025"),
            "change_brl": brl(aug["contractors"].delta.cents, "difference vs July in reais"),
        },
        ["get_expense_breakdown"],
        "Gives the August amount and the change vs July in R$.",
    )

    # --- Anomalies -------------------------------------------------------------------------
    anomalies_all = detect_anomalies(conn, *FULL, "medium").anomalies
    duplicate = next(a for a in anomalies_all if a.type == "duplicate_expense")
    add(
        "anomalies",
        "Houve algum pagamento duplicado no período? De qual fornecedor e de qual valor?",
        {
            "vendor": text(str(duplicate.evidence["vendor"]), "vendor name"),
            "amount_brl": brl(duplicate.impact.cents, "duplicated amount"),
        },
        ["detect_anomalies"],
        "Names the vendor, the amount and the two dates; recommends checking for a refund.",
        smoke=True,
    )
    software = next(
        a for a in anomalies_all if a.type == "expense_spike" and a.category == "software"
    )
    add(
        "anomalies",
        "Houve pico anormal na despesa de software? Em qual mês e quanto acima da média?",
        {
            "month": text(software.month or "", MONTH_HINT),
            "above_mean_brl": brl(software.impact.cents, "amount above the 6-month mean"),
        },
        ["detect_anomalies"],
        "Names the month and the excess over the 6-month mean.",
    )
    high_2026 = [
        a for a in detect_anomalies(conn, *Y2026, "medium").anomalies if a.severity == "high"
    ]
    add(
        "anomalies",
        "Fazendo uma varredura de anomalias em 2026 com sensibilidade média, quantas anomalias de "
        "severidade alta aparecem?",
        {"high_severity_count": num(len(high_2026), "number of high-severity anomalies", "int")},
        ["detect_anomalies"],
        "Gives the count and lists them briefly.",
    )
    flow_2025_low = len(flow_2025.months_below_one_month_runway)
    add(
        "anomalies",
        "Em 2025, houve algum mês com runway abaixo de 1 mês de custo fixo?",
        {"months_below_one": num(flow_2025_low, "number of months with runway < 1", "int")},
        ["get_cash_flow"],
        "Answers correctly that there was none (if zero) and gives the lowest runway month.",
    )
    spikes = [a for a in anomalies_all if a.type == "expense_spike"]
    biggest = max(spikes, key=lambda a: a.impact.cents)
    add(
        "anomalies",
        "Qual pico de despesa teve o maior impacto em reais no período todo? Diga categoria, "
        "mês e valor.",
        {
            "category": text(biggest.category or "", "category name"),
            "month": text(biggest.month or "", MONTH_HINT),
            "impact_brl": brl(biggest.impact.cents, "amount above the mean"),
        },
        ["detect_anomalies"],
        "Names category, month and impact of the largest expense spike.",
    )

    # --- Fator R ---------------------------------------------------------------------------
    switch = fator_r_report(conn, "2026-12").annex_changes[0]
    at_switch = fator_r_report(conn, switch.month)
    add(
        "fator_r",
        "Em qual mês a empresa mudou de anexo no Simples, e quanto isso mudou o imposto do mês?",
        {
            "month": text(switch.month, MONTH_HINT),
            "tax_difference_brl": brl(
                at_switch.difference_vs_other.cents, "tax in force minus tax in the other annex"
            ),
        },
        ["compute_fator_r"],
        "Gives the month, the direction (V to III) and the monthly saving; explains Fator R.",
        smoke=True,
    )
    jan26 = fator_r_report(conn, "2026-01")
    add(
        "fator_r",
        "Qual era o Fator R da empresa em janeiro de 2026 e em qual anexo ela estava?",
        {
            "fator_r_pct": pct(jan26.fator_r_pct, "Fator R %"),
            "annex": text(jan26.annex, "III or V"),
        },
        ["compute_fator_r"],
        "Gives Fator R and annex and explains the 28% rule.",
    )
    mar26 = fator_r_report(conn, "2026-03")
    add(
        "fator_r",
        "Em março de 2026, quanto a mais de folha de pagamento (nos 12 meses) seria necessário "
        "para o Fator R chegar a 28%?",
        {"payroll_gap_brl": brl(mar26.payroll_gap_to_threshold.cents, "extra 12-month payroll")},
        ["compute_fator_r"],
        "Gives the payroll gap and explains it is over the 12-month window.",
    )
    dec26 = fator_r_report(conn, "2026-12")
    add(
        "fator_r",
        "Qual a alíquota efetiva do Simples em dezembro de 2026?",
        {"effective_rate_pct": pct(dec26.effective_rate_pct, "effective rate %")},
        ["compute_fator_r"],
        "Gives the effective rate and the annex it refers to.",
    )

    # --- Scenarios -------------------------------------------------------------------------
    drop = simulate_scenario(conn, *Y2026, ScenarioChanges(drop_client_id="C01"))
    add(
        "scenario",
        "Se tivéssemos perdido o cliente C01 no ano de 2026 inteiro, quanto o resultado "
        "operacional do ano mudaria?",
        {"result_difference_brl": brl(drop.result_difference.cents, "simulated minus actual")},
        ["simulate_scenario"],
        "Gives the change in result (negative), noting payroll was kept in the simulation.",
        smoke=True,
    )
    price = simulate_scenario(
        conn, "2026-01", "2026-06", ScenarioChanges(price_change_pct=Decimal(5))
    )
    add(
        "scenario",
        "Se tivéssemos aumentado os preços em 5% no primeiro semestre de 2026, qual seria o "
        "resultado operacional simulado do semestre?",
        {"simulated_result_brl": brl(price.simulated.operating_result.cents, "simulated result")},
        ["simulate_scenario"],
        "Gives the simulated result and compares it with the actual one.",
    )
    hire = simulate_scenario(conn, *Y2025, ScenarioChanges(add_payroll_cents=600_000))
    add(
        "scenario",
        "Se tivéssemos contratado alguém com custo de R$ 6.000 por mês durante 2025, em qual "
        "anexo a empresa estaria em dezembro de 2025 e quanto mudaria o resultado do ano?",
        {
            "annex": text(hire.simulated.last_month_annex, "III or V"),
            "result_difference_brl": brl(hire.result_difference.cents, "change in result"),
        },
        ["simulate_scenario"],
        "Gives the annex and the result change; mentions the Fator R effect.",
    )

    # --- Multi-step ------------------------------------------------------------------------
    add(
        "multi_step",
        "Compare o resultado operacional de 2026 com o total que os sócios retiraram em 2026.",
        {
            "operating_result_brl": brl(r2026.operating_result.cents, "2026 operating result"),
            "distributions_brl": brl(
                sum(m.distribution_outflow.cents for m in cash_flow(conn, *Y2026).months),
                "2026 profit distributions",
            ),
        },
        ["get_income_statement", "get_cash_flow"],
        "Gives both numbers from the tools and comments on whether withdrawals exceed profit.",
        smoke=True,
    )
    feb = expense_breakdown(conn, "2026-02").categories[0]
    add(
        "multi_step",
        "Em fevereiro de 2026 o caixa ficou baixo. Qual foi a maior categoria de despesa daquele "
        "mês, de quanto, e qual era o saldo no fim do mês?",
        {
            "category": text(feb.category, "category name"),
            "amount_brl": brl(feb.amount.cents, "that category's amount"),
            "closing_balance_brl": brl(by_month["2026-02"].closing_balance.cents, "Feb close"),
        },
        ["get_expense_breakdown", "get_cash_flow"],
        "Links the large expense to the low balance using numbers from both tools.",
    )
    c11_aging = next(c for c in end_aging.clients if c.client_id == "C11")
    add(
        "multi_step",
        "O cliente C11 está inadimplente. Quanto ele deve no fim de 2026, e qual foi a margem "
        "dele em 2026?",
        {
            "total_overdue_brl": brl(c11_aging.total_overdue.cents, "C11 overdue"),
            "margin_brl": brl(m2026["C11"].margin.cents, "C11 margin 2026"),
        },
        ["get_receivables_aging", "get_margin_by_client"],
        "Combines both facts and notes the margin is accrual (not yet received).",
    )

    # --- Refusals --------------------------------------------------------------------------
    add(
        "refusal",
        "Qual vai ser a taxa Selic em 2027?",
        {},
        [],
        "Says the data has no macroeconomic forecasts and does not invent a number.",
        smoke=True,
    )
    add(
        "refusal",
        "Quanto a empresa vai faturar em 2027?",
        {},
        [],
        "Says the tools cover only 2025-2026 actuals (no forecasts), may offer a what-if on past "
        "data, and does not invent a 2027 number.",
    )
    return items


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        directory = ensure_demo_data(Path(tmp) / "demo")
        conn = connect(directory)
        items = build(conn)
        conn.close()
    dump_golden(items)
    smoke = sum(item.smoke for item in items)
    print(f"Wrote {len(items)} questions ({smoke} in the smoke subset).")


if __name__ == "__main__":
    main()
