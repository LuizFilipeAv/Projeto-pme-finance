from datetime import date
from decimal import Decimal

import duckdb
import pytest

from pme_finance_mcp.analytics.scenarios import CategoryCut, ScenarioChanges, simulate_scenario
from pme_finance_mcp.data.schema import Client, PriorHistory
from pme_finance_mcp.models import NotFoundError
from tests.factories import balances, build_connection, employee, expense, invoice

BASE_RESULT = 10_265_000


@pytest.fixture
def conn() -> duckdb.DuckDBPyConnection:
    """2024: R$ 100k revenue, R$ 25k payroll per month (Fator R 25%, Anexo V).

    Jan and Feb/2025: C01 R$ 60k + C02 R$ 40k revenue; one employee R$ 20k + 8% FGTS;
    contractors R$ 5k allocated to C02; software R$ 3k.
    Base per month: tax V 19.075% x 100k = 19,075 (Feb RBT12 is still 1.2M).
    Base result = 200,000 - 38,150 - (2 x 21,600 + 2 x 5,000) - 6,000 = 102,650.
    """
    prior = [
        PriorHistory(month=f"2024-{m:02d}", gross_revenue_cents=10_000_000, payroll_cents=2_500_000)
        for m in range(1, 13)
    ]
    rows_inv, rows_exp, rows_pay = [], [], []
    for n, month in enumerate((1, 2)):
        day = date(2025, month, 5)
        rows_inv += [
            invoice(f"I{n}a", "C01", day, 6_000_000),
            invoice(f"I{n}b", "C02", day, 4_000_000),
        ]
        rows_exp += [
            expense(f"E{n}a", day, "contractors", 500_000, client_id="C02"),
            expense(f"E{n}b", day, "software", 300_000),
            expense(f"E{n}c", day, "taxes", 999_999),
        ]
        rows_pay.append(employee(f"2025-{month:02d}", "EMP01", 2_000_000))
    clients = [
        Client(client_id=c, name=c, segment="x", since=date(2024, 1, 1), status="active")
        for c in ("C01", "C02")
    ]
    return build_connection(
        clients=clients,
        prior_history=prior,
        invoices=rows_inv,
        expenses=rows_exp,
        payroll=rows_pay,
        bank_balance=balances((date(2025, 1, 31), 0), (date(2025, 2, 28), 0)),
    )


def test_no_changes_reproduces_base(conn: duckdb.DuckDBPyConnection) -> None:
    result = simulate_scenario(conn, "2025-01", "2025-02", ScenarioChanges())
    assert result.base == result.simulated
    assert result.base.simples_tax.cents == 3_815_000
    assert result.base.cost_of_services.cents == 5_320_000
    assert result.base.operating_expenses.cents == 300_000 * 2
    assert result.base.operating_result.cents == BASE_RESULT
    assert result.result_difference.cents == 0
    # Feb payroll12 = 11 x 25k + 21.6k = 296.6k / 1.2M = 24.7166%
    assert result.base.last_month_fator_r_pct == Decimal("24.72")


def test_drop_client_removes_revenue_and_direct_expenses(conn: duckdb.DuckDBPyConnection) -> None:
    result = simulate_scenario(conn, "2025-01", "2025-02", ScenarioChanges(drop_client_id="C02"))
    sim = result.simulated
    # Jan: 60k x 19.075% = 11,445. Feb: RBT12 = 1.1M + 60k = 1.16M,
    # rate (1.16M x 20.5% - 17,100) / 1.16M = 19.02586%, x 60k = 11,415.5172 -> 11,415.52
    assert sim.simples_tax.cents == 1_144_500 + 1_141_552
    assert sim.cost_of_services.cents == 4_320_000
    # 120,000 - 22,860.52 - 43,200 - 6,000 = 47,939.48
    assert sim.operating_result.cents == 4_793_948
    assert result.result_difference.cents == 4_793_948 - BASE_RESULT
    assert result.cash_difference == result.result_difference


def test_price_increase_recomputes_rbt12(conn: duckdb.DuckDBPyConnection) -> None:
    changes = ScenarioChanges(price_change_pct=Decimal(10))
    sim = simulate_scenario(conn, "2025-01", "2025-02", changes).simulated
    # Jan 110k x 19.075% = 20,982.50; Feb RBT12 1.21M -> 19.0867768% x 110k = 20,995.45
    assert sim.simples_tax.cents == 2_098_250 + 2_099_545
    assert sim.operating_result.cents == 22_000_000 - 4_197_795 - 5_320_000 - 600_000


def test_extra_payroll_can_switch_annex(conn: duckdb.DuckDBPyConnection) -> None:
    changes = ScenarioChanges(add_payroll_cents=7_000_000)
    result = simulate_scenario(conn, "2025-01", "2025-02", changes)
    sim = result.simulated
    # Feb payroll12 = 275k + 91.6k = 366.6k / 1.2M = 30.55% -> Anexo III: 13.03% x 100k
    assert sim.last_month_annex == "III"
    assert result.base.last_month_annex == "V"
    assert sim.last_month_fator_r_pct == Decimal("30.55")
    assert sim.simples_tax.cents == 1_907_500 + 1_303_000
    assert sim.operating_result.cents == 20_000_000 - 3_210_500 - 19_320_000 - 600_000


def test_category_cut(conn: duckdb.DuckDBPyConnection) -> None:
    changes = ScenarioChanges(
        cut_expense_category=CategoryCut(category="software", pct=Decimal(50))
    )
    result = simulate_scenario(conn, "2025-01", "2025-02", changes)
    assert result.result_difference.cents == 300_000


def test_unknown_client_and_category_are_rejected(conn: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(NotFoundError, match="C99"):
        simulate_scenario(conn, "2025-01", "2025-02", ScenarioChanges(drop_client_id="C99"))
    bad_cut = CategoryCut(category="taxes", pct=Decimal(10))
    with pytest.raises(NotFoundError, match="available: contractors, software"):
        simulate_scenario(conn, "2025-01", "2025-02", ScenarioChanges(cut_expense_category=bad_cut))
