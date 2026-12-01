"""Fator R report: annex in force, tax under both annexes and the annex timeline."""

from __future__ import annotations

import itertools
from decimal import ROUND_CEILING, Decimal

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from pme_finance_mcp.analytics.common import (
    FATOR_R_WINDOW,
    available_months,
    payroll_by_month,
    require_month,
    revenue_by_month,
    tax_timeline,
)
from pme_finance_mcp.models import AnalyticsResult, Money, money, pct_from_fraction
from pme_finance_mcp.periods import add_months
from pme_finance_mcp.tax.simples import Annex, effective_rate, fator_r, load_tables, monthly_tax


class AnnexMonth(BaseModel):
    model_config = ConfigDict(frozen=True)

    month: str
    fator_r_pct: Decimal | None = Field(description="Fator R of the month, in percent.")
    annex: Annex


class AnnexChange(BaseModel):
    model_config = ConfigDict(frozen=True)

    month: str = Field(description="First month taxed under the new annex.")
    from_annex: Annex
    to_annex: Annex


class FatorRReport(AnalyticsResult):
    reference_month: str = Field(description="Assessment month (YYYY-MM).")
    window_start: str = Field(description="First month of the 12-month window.")
    window_end: str = Field(description="Last month of the 12-month window (month before).")
    payroll_12m: Money = Field(description="Salaries + FGTS + pro-labore over the window.")
    rbt12: Money = Field(description="Gross revenue over the window (RBT12).")
    fator_r_pct: Decimal | None = Field(description="payroll_12m / RBT12, in percent.")
    threshold_pct: Decimal = Field(description="Fator R threshold for Anexo III (28%).")
    annex: Annex = Field(description="Annex in force: III if Fator R >= 28%, else V.")
    effective_rate_pct: Decimal = Field(description="Effective Simples rate of the annex.")
    revenue_month: Money = Field(description="Gross revenue of the reference month.")
    tax_month: Money = Field(description="Estimated Simples tax of the reference month.")
    other_annex: Annex
    other_effective_rate_pct: Decimal
    other_tax_month: Money = Field(description="Tax of the month if the other annex applied.")
    difference_vs_other: Money = Field(
        description="tax_month - other_tax_month. Negative means the annex in force saves money."
    )
    payroll_gap_to_threshold: Money = Field(
        description="Extra 12-month payroll needed to reach 28% (zero when already in Anexo III)."
    )
    annex_timeline: list[AnnexMonth] = Field(description="Annex of every month in the data.")
    annex_changes: list[AnnexChange] = Field(description="Months where the annex changed.")


def fator_r_report(conn: duckdb.DuckDBPyConnection, reference_month: str) -> FatorRReport:
    """Fator R, annex and tax of `reference_month`, compared with the other annex."""
    require_month(conn, reference_month)
    revenue = revenue_by_month(conn)
    payroll = payroll_by_month(conn)
    months = available_months(conn)
    timeline = tax_timeline(revenue, payroll, months)
    current = timeline[reference_month]
    other: Annex = "V" if current.annex == "III" else "III"
    other_tax = monthly_tax(current.revenue, current.rbt12, other)

    threshold = load_tables().fator_r_threshold
    needed = (threshold * current.rbt12).to_integral_value(rounding=ROUND_CEILING)
    gap = max(0, int(needed) - current.payroll12)

    annex_months = [
        AnnexMonth(
            month=m.month,
            fator_r_pct=_fator_r_pct(m.payroll12, m.rbt12),
            annex=m.annex,
        )
        for m in timeline.values()
    ]
    changes = [
        AnnexChange(month=cur.month, from_annex=prev.annex, to_annex=cur.annex)
        for prev, cur in itertools.pairwise(annex_months)
        if prev.annex != cur.annex
    ]
    return FatorRReport(
        reference_month=reference_month,
        window_start=add_months(reference_month, -FATOR_R_WINDOW),
        window_end=add_months(reference_month, -1),
        payroll_12m=money(current.payroll12),
        rbt12=money(current.rbt12),
        fator_r_pct=_fator_r_pct(current.payroll12, current.rbt12),
        threshold_pct=pct_from_fraction(threshold),
        annex=current.annex,
        effective_rate_pct=pct_from_fraction(effective_rate(current.rbt12, current.annex)),
        revenue_month=money(current.revenue),
        tax_month=money(current.tax),
        other_annex=other,
        other_effective_rate_pct=pct_from_fraction(effective_rate(current.rbt12, other)),
        other_tax_month=money(other_tax),
        difference_vs_other=money(current.tax - other_tax),
        payroll_gap_to_threshold=money(gap),
        annex_timeline=annex_months,
        annex_changes=changes,
    )


def _fator_r_pct(payroll12: int, rbt12: int) -> Decimal | None:
    value = fator_r(payroll12, rbt12)
    return None if value is None else pct_from_fraction(value)
