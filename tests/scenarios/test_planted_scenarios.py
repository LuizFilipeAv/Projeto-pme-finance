"""With seed 42 each planted scenario is surfaced by the analytics behind its tool."""

from datetime import date
from decimal import Decimal
from typing import Any

import duckdb

from pme_finance_mcp.analytics.cashflow import cash_flow
from pme_finance_mcp.analytics.clients import margin_by_client
from pme_finance_mcp.analytics.fator_r import fator_r_report
from pme_finance_mcp.analytics.receivables import receivables_aging

FULL = ("2025-01", "2026-12")


def test_a1_negative_margin_client(
    demo_conn: duckdb.DuckDBPyConnection, demo_truth: dict[str, Any]
) -> None:
    truth = demo_truth["A1"]
    result = margin_by_client(demo_conn, *FULL, top_n=5)
    negative = {c.client_id: c for c in result.negative_margin_clients}
    assert list(negative) == [truth["client_id"]]
    assert negative["C07"].revenue.cents == truth["revenue_cents"]
    assert negative["C07"].margin.cents == truth["margin_cents"]


def test_a3_annex_switch(demo_conn: duckdb.DuckDBPyConnection, demo_truth: dict[str, Any]) -> None:
    truth = demo_truth["A3"]
    report = fator_r_report(demo_conn, truth["month"])
    assert [(c.month, c.from_annex, c.to_annex) for c in report.annex_changes] == [
        (truth["month"], truth["from_annex"], truth["to_annex"])
    ]
    assert report.annex == truth["to_annex"]
    assert report.fator_r_pct == Decimal(truth["fator_r_after_pct"])
    assert report.tax_month.cents == truth["tax_cents"]
    assert report.difference_vs_other.cents == truth["tax_delta_cents"]


def test_a4_overdue_client(
    demo_conn: duckdb.DuckDBPyConnection, demo_truth: dict[str, Any]
) -> None:
    truth = demo_truth["A4"]
    aging = receivables_aging(demo_conn, date.fromisoformat(truth["as_of"]))
    top = aging.clients[0]
    assert top.client_id == truth["client_id"]
    assert top.overdue_invoice_ids == truth["invoice_ids"]
    assert top.total_overdue.cents == truth["total_overdue_cents"]
    assert top.d61_90.cents + top.d90_plus.cents > 0
    others_over_60 = [
        c.client_id for c in aging.clients[1:] if c.d61_90.cents + c.d90_plus.cents > 0
    ]
    assert others_over_60 == []


def test_a5_revenue_concentration(
    demo_conn: duckdb.DuckDBPyConnection, demo_truth: dict[str, Any]
) -> None:
    truth = demo_truth["A5"]
    result = margin_by_client(demo_conn, *FULL)
    assert result.largest_client_id == truth["client_id"]
    assert result.largest_revenue_share_pct == Decimal(truth["share_pct"])
    assert result.concentration_risk is True
    assert result.total_revenue.cents == truth["total_revenue_cents"]


def test_a6_short_runway(demo_conn: duckdb.DuckDBPyConnection, demo_truth: dict[str, Any]) -> None:
    truth = demo_truth["A6"]
    flow = cash_flow(demo_conn, *FULL)
    assert flow.months_below_one_month_runway == [truth["month"]]
    month = next(m for m in flow.months if m.month == truth["month"])
    assert month.closing_balance.cents == truth["closing_balance_cents"]
    assert month.fixed_cost_avg_3m.cents == truth["fixed_cost_avg_3m_cents"]
    assert month.runway_months == Decimal(truth["runway_months"])
    assert flow.lowest_runway_month == truth["month"]
