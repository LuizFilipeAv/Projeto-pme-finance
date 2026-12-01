from datetime import date
from decimal import Decimal

import duckdb
import pytest

from pme_finance_mcp.analytics.fator_r import fator_r_report
from pme_finance_mcp.data.schema import PriorHistory
from pme_finance_mcp.models import PeriodOutOfRangeError
from tests.factories import balances, build_connection, invoice, partner


@pytest.fixture
def conn() -> duckdb.DuckDBPyConnection:
    """2024: R$ 100k revenue and R$ 25k payroll per month.

    Jan/2025 pro-labore R$ 61.000 lifts Feb payroll12 to 28% (Anexo III); Feb pro-labore
    R$ 1.000 drops Mar payroll12 back below 28% (Anexo V).
    """
    prior = [
        PriorHistory(month=f"2024-{m:02d}", gross_revenue_cents=10_000_000, payroll_cents=2_500_000)
        for m in range(1, 13)
    ]
    return build_connection(
        prior_history=prior,
        invoices=[
            invoice("I1", "C01", date(2025, 1, 5), 10_000_000),
            invoice("I2", "C01", date(2025, 2, 5), 10_000_000),
            invoice("I3", "C01", date(2025, 3, 5), 10_000_000),
        ],
        payroll=[
            partner("2025-01", "PTN01", 6_100_000),
            partner("2025-02", "PTN01", 100_000),
            partner("2025-03", "PTN01", 100_000),
        ],
        bank_balance=balances(
            (date(2025, 1, 31), 0), (date(2025, 2, 28), 0), (date(2025, 3, 31), 0)
        ),
    )


def test_annex_v_month_compares_with_annex_iii(conn: duckdb.DuckDBPyConnection) -> None:
    report = fator_r_report(conn, "2025-01")
    assert (report.window_start, report.window_end) == ("2024-01", "2024-12")
    assert report.fator_r_pct == Decimal("25.00")
    assert report.annex == "V"
    # V: 228,900 / 1.2M = 19.075% of R$ 100k; III: 156,360 / 1.2M = 13.03%
    assert report.effective_rate_pct == Decimal("19.08")
    assert report.tax_month.cents == 1_907_500
    assert report.other_tax_month.cents == 1_303_000
    assert report.difference_vs_other.cents == 604_500
    # 28% of 1.2M = 336,000; payroll12 = 300,000 -> gap R$ 36.000
    assert report.payroll_gap_to_threshold.cents == 3_600_000


def test_annex_iii_month_has_negative_difference_and_no_gap(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    report = fator_r_report(conn, "2025-02")
    assert report.annex == "III"
    assert report.fator_r_pct == Decimal("28.00")
    assert report.difference_vs_other.cents == -604_500
    assert report.payroll_gap_to_threshold.cents == 0


def test_timeline_lists_every_switch(conn: duckdb.DuckDBPyConnection) -> None:
    report = fator_r_report(conn, "2025-03")
    assert [(m.month, m.annex) for m in report.annex_timeline] == [
        ("2025-01", "V"),
        ("2025-02", "III"),
        ("2025-03", "V"),
    ]
    assert [(c.month, c.from_annex, c.to_annex) for c in report.annex_changes] == [
        ("2025-02", "V", "III"),
        ("2025-03", "III", "V"),
    ]


def test_month_outside_data_is_rejected(conn: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(PeriodOutOfRangeError):
        fator_r_report(conn, "2025-04")
