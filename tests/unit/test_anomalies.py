"""Unit tests for anomaly detection (hand-computed)."""

from __future__ import annotations

from datetime import date

from tests.factories import balances, build_connection, expense, invoice

from pme_finance_mcp.analytics.anomalies import detect_anomalies
from pme_finance_mcp.data.schema import Client


def test_expense_spike_planted_and_mild_not_flagged() -> None:
    expenses = []
    months_hist = ["2025-07", "2025-08", "2025-09", "2025-10", "2025-11", "2025-12"]
    for i, ym in enumerate(months_hist):
        y, m = int(ym[:4]), int(ym[5:7])
        expenses.append(expense(f"H{i}", date(y, m, 5), "software", 100_000, vendor="V"))
    expenses.append(expense("S1", date(2026, 1, 5), "software", 300_000, vendor="V"))
    bal_list = []
    for ym in [*months_hist, "2026-01", "2026-02"]:
        y, m = int(ym[:4]), int(ym[5:7])
        bal_list.append((date(y, m, 28), 0))
    conn = build_connection(expenses=expenses, bank_balance=balances(*bal_list))
    res = detect_anomalies(conn, "2026-01", "2026-01", sensitivity="medium")
    spikes = [
        a
        for a in res.anomalies
        if a.type == "expense_spike" and a.category == "software" and a.month == "2026-01"
    ]
    assert len(spikes) == 1
    assert spikes[0].severity == "high"
    assert spikes[0].impact.cents == 200_000

    # mild +10% => not flagged
    expenses2 = []
    for i, ym in enumerate(months_hist):
        y, m = int(ym[:4]), int(ym[5:7])
        expenses2.append(expense(f"H2{i}", date(y, m, 5), "software", 100_000, vendor="V"))
    expenses2.append(expense("M1", date(2026, 1, 5), "software", 110_000, vendor="V"))
    conn2 = build_connection(expenses=expenses2, bank_balance=balances(*bal_list))
    res2 = detect_anomalies(conn2, "2026-01", "2026-01", sensitivity="medium")
    spikes2 = [a for a in res2.anomalies if a.type == "expense_spike" and a.category == "software"]
    assert len(spikes2) == 0


def test_expense_spike_std_gt_zero_hand_computed() -> None:
    # mean=700000/6, var=25000000000/18; increase large => high
    months_hist = ["2025-07", "2025-08", "2025-09", "2025-10", "2025-11", "2025-12"]
    vals = [100_000, 100_000, 100_000, 100_000, 100_000, 200_000]
    expenses = []
    for i, (ym, v) in enumerate(zip(months_hist, vals, strict=True)):
        y, m = int(ym[:4]), int(ym[5:7])
        expenses.append(expense(f"R{i}", date(y, m, 5), "rent", v, vendor="V"))
    expenses.append(expense("R6", date(2026, 1, 5), "rent", 500_000, vendor="V"))
    bal_list = []
    for ym in [*months_hist, "2026-01"]:
        y, m = int(ym[:4]), int(ym[5:7])
        bal_list.append((date(y, m, 28), 0))
    conn = build_connection(expenses=expenses, bank_balance=balances(*bal_list))
    res = detect_anomalies(conn, "2026-01", "2026-01", sensitivity="medium")
    spikes = [a for a in res.anomalies if a.type == "expense_spike" and a.category == "rent"]
    assert len(spikes) == 1
    assert spikes[0].severity == "high"


def test_expense_spike_fewer_than_3_history_months_no_spike() -> None:
    expenses = [
        expense("H1", date(2025, 11, 5), "software", 100_000, vendor="V"),
        expense("H2", date(2025, 12, 5), "software", 100_000, vendor="V"),
        expense("S1", date(2026, 1, 5), "software", 500_000, vendor="V"),
    ]
    bal_list = [(date(2025, 11, 30), 0), (date(2025, 12, 31), 0), (date(2026, 1, 31), 0)]
    conn = build_connection(expenses=expenses, bank_balance=balances(*bal_list))
    res = detect_anomalies(conn, "2026-01", "2026-01", sensitivity="medium")
    spikes = [a for a in res.anomalies if a.type == "expense_spike"]
    assert len(spikes) == 0


def test_duplicate_expense_within_3_days_flagged_and_outside_not_flagged() -> None:
    # flagged within 3 days
    expenses = [
        expense("E1", date(2026, 1, 10), "software", 50_000, vendor="Acme"),
        expense("E2", date(2026, 1, 12), "software", 50_000, vendor="Acme"),
    ]
    conn = build_connection(
        expenses=expenses,
        bank_balance=balances(
            (date(2026, 1, 31), 0),
        ),
    )
    res = detect_anomalies(conn, "2026-01", "2026-01")
    dups = [a for a in res.anomalies if a.type == "duplicate_expense"]
    assert len(dups) >= 1
    assert dups[0].severity == "medium"
    assert dups[0].impact.cents == 50_000

    # 4 days apart NOT flagged
    expenses2 = [
        expense("E3", date(2026, 1, 10), "software", 50_000, vendor="Acme2"),
        expense("E4", date(2026, 1, 14), "software", 50_000, vendor="Acme2"),
    ]
    conn2 = build_connection(
        expenses=expenses2,
        bank_balance=balances(
            (date(2026, 1, 31), 0),
        ),
    )
    res2 = detect_anomalies(conn2, "2026-01", "2026-01")
    dups2 = [
        a
        for a in res2.anomalies
        if a.type == "duplicate_expense" and a.evidence.get("vendor") == "Acme2"
    ]
    assert len(dups2) == 0

    # same vendor different amount NOT flagged
    expenses3 = [
        expense("E5", date(2026, 1, 10), "software", 50_000, vendor="Acme3"),
        expense("E6", date(2026, 1, 11), "software", 60_000, vendor="Acme3"),
    ]
    conn3 = build_connection(
        expenses=expenses3,
        bank_balance=balances(
            (date(2026, 1, 31), 0),
        ),
    )
    res3 = detect_anomalies(conn3, "2026-01", "2026-01")
    dups3 = [
        a
        for a in res3.anomalies
        if a.type == "duplicate_expense" and a.evidence.get("vendor") == "Acme3"
    ]
    assert len(dups3) == 0


def test_revenue_concentration_35_percent() -> None:

    # C1 has 350000 of 1000000 => 35% > 30 => medium (not >40)
    clients = [
        Client(
            client_id="C1",
            name="Client One",
            segment="retail",
            since=date(2025, 1, 1),
            status="active",
        ),
        Client(
            client_id="C2",
            name="Client Two",
            segment="retail",
            since=date(2025, 1, 1),
            status="active",
        ),
    ]
    invoices = [
        invoice("INV1", "C1", date(2026, 1, 10), 350_000),
        invoice("INV2", "C2", date(2026, 1, 10), 650_000),
    ]
    conn = build_connection(
        clients=clients,
        invoices=invoices,
        bank_balance=balances(
            (date(2026, 1, 31), 0),
        ),
    )
    res = detect_anomalies(conn, "2026-01", "2026-01")
    conc = [a for a in res.anomalies if a.type == "revenue_concentration"]
    assert len(conc) == 2
    by_client = {c.client_id: c for c in conc}
    assert by_client["C1"].severity == "medium"
    assert by_client["C1"].impact.cents == 350_000
    assert by_client["C2"].severity == "high"


def test_negative_margin_client_and_low_runway_and_overdue_concentration() -> None:

    # Negative margin: client has revenue but very high allocated direct expense => margin < 0
    clients = [
        Client(
            client_id="C1",
            name="Client One",
            segment="retail",
            since=date(2025, 1, 1),
            status="active",
        ),
    ]
    invoices = [invoice("INV1", "C1", date(2026, 1, 10), 100_000)]
    # direct expense allocated to C1 of 200000 => margin -100000
    exps = [expense("E1", date(2026, 1, 5), "contractors", 200_000, vendor="X", client_id="C1")]
    conn = build_connection(
        clients=clients,
        invoices=invoices,
        expenses=exps,
        bank_balance=balances(
            (date(2026, 1, 31), 500_000),
        ),
    )
    res = detect_anomalies(conn, "2026-01", "2026-01")
    neg = [a for a in res.anomalies if a.type == "negative_margin_client"]
    assert len(neg) == 1
    assert neg[0].client_id == "C1"
    assert neg[0].impact.cents == 100_000  # -margin => +100000

    # Low runway: fixed cost high vs closing balance.
    clients2 = [
        Client(
            client_id="C1",
            name="Client One",
            segment="retail",
            since=date(2025, 1, 1),
            status="active",
        )
    ]
    # fixed 100000/mo, closing 80000 => runway 0.8 (medium)
    exps2 = [expense("E2", date(2026, 1, 5), "rent", 100_000, vendor="L", recurring=True)]
    conn2 = build_connection(
        clients=clients2,
        expenses=exps2,
        bank_balance=balances(
            (date(2026, 1, 31), 80_000),
        ),
    )
    res2 = detect_anomalies(conn2, "2026-01", "2026-01")
    lows = [a for a in res2.anomalies if a.type == "low_runway"]
    assert len(lows) == 1
    assert lows[0].month == "2026-01"
    assert lows[0].severity == "medium"  # 0.8 >=0.5

    # Overdue concentration: >=2 invoices >30 days overdue for same client at as_of=end
    clients3 = [
        Client(
            client_id="C1",
            name="Client One",
            segment="retail",
            since=date(2025, 1, 1),
            status="active",
        )
    ]
    # due 2025-11-16/20, as_of 2026-01-31 => >30 days overdue
    invs3 = [
        invoice("INV10", "C1", date(2025, 11, 1), 50_000, due=date(2025, 11, 16)),
        invoice("INV11", "C1", date(2025, 11, 5), 30_000, due=date(2025, 11, 20)),
    ]
    conn3 = build_connection(
        clients=clients3,
        invoices=invs3,
        bank_balance=balances(
            (date(2025, 11, 30), 0), (date(2025, 12, 31), 0), (date(2026, 1, 31), 0)
        ),
    )
    res3 = detect_anomalies(conn3, "2025-11", "2026-01")
    ocs = [a for a in res3.anomalies if a.type == "overdue_concentration"]
    assert len(ocs) == 1
    assert ocs[0].client_id == "C1"
    # both >30, none >60? 76>60 => high
    assert ocs[0].severity == "high"


def test_sensitivity_changes_result() -> None:
    expenses = []
    months_hist = ["2025-07", "2025-08", "2025-09", "2025-10", "2025-11", "2025-12"]
    for i, ym in enumerate(months_hist):
        y, m = int(ym[:4]), int(ym[5:7])
        expenses.append(expense(f"H{i}", date(y, m, 5), "software", 100_000, vendor="V"))
    expenses.append(expense("S1", date(2026, 1, 5), "software", 180_000, vendor="V"))
    bal_list = []
    for ym in [*months_hist, "2026-01"]:
        y, m = int(ym[:4]), int(ym[5:7])
        bal_list.append((date(y, m, 28), 0))
    conn = build_connection(expenses=expenses, bank_balance=balances(*bal_list))
    res_med = detect_anomalies(conn, "2026-01", "2026-01", sensitivity="medium")
    res_low = detect_anomalies(conn, "2026-01", "2026-01", sensitivity="low")
    spikes_med = [a for a in res_med.anomalies if a.type == "expense_spike"]
    spikes_low = [a for a in res_low.anomalies if a.type == "expense_spike"]
    assert len(spikes_med) >= 1
    assert len(spikes_low) == 0
