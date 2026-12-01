"""Open-invoice aging as of a date inside the dataset."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Literal

import duckdb
from pydantic import BaseModel

from pme_finance_mcp.analytics.common import available_months, require_month
from pme_finance_mcp.models import AnalyticsResult, Money, PeriodOutOfRangeError, money
from pme_finance_mcp.periods import last_day, month_of

Bucket = Literal["not_due", "d1_30", "d31_60", "d61_90", "d90_plus"]
BUCKETS: tuple[Bucket, ...] = ("not_due", "d1_30", "d31_60", "d61_90", "d90_plus")


class ClientAging(BaseModel):
    """Aging totals and overdue invoice ids of one client."""

    client_id: str
    name: str
    not_due: Money
    d1_30: Money
    d31_60: Money
    d61_90: Money
    d90_plus: Money
    total_open: Money
    total_overdue: Money
    overdue_invoices: int
    oldest_days_overdue: int | None
    overdue_invoice_ids: list[str]


class ReceivablesAging(AnalyticsResult):
    """Aging snapshot and per-client open invoices."""

    as_of: date
    not_due: Money
    d1_30: Money
    d31_60: Money
    d61_90: Money
    d90_plus: Money
    total_open: Money
    total_overdue: Money
    clients: list[ClientAging]


def receivables_aging(
    conn: duckdb.DuckDBPyConnection, as_of: date | None = None
) -> ReceivablesAging:
    """Bucket every invoice open at `as_of` by days past its due date."""
    months = available_months(conn)
    if not months:
        raise PeriodOutOfRangeError("the dataset has no months")
    if as_of is None:
        as_of = last_day(months[-1])
    require_month(conn, month_of(as_of))

    names = {
        str(client_id): str(name)
        for client_id, name in conn.execute("SELECT client_id, name FROM clients").fetchall()
    }
    totals = dict.fromkeys(BUCKETS, 0)
    client_buckets: dict[str, dict[Bucket, int]] = defaultdict(lambda: dict.fromkeys(BUCKETS, 0))
    client_totals: dict[str, int] = defaultdict(int)
    client_overdue: dict[str, int] = defaultdict(int)
    client_oldest: dict[str, int] = defaultdict(int)
    client_ids: dict[str, list[str]] = defaultdict(list)

    rows = conn.execute(
        """
        SELECT invoice_id, client_id, amount_cents, due_date
        FROM invoices
        WHERE issue_date <= ? AND (paid_date IS NULL OR paid_date > ?)
        """,
        [as_of, as_of],
    ).fetchall()
    for invoice_id, client_id, amount, due_date in rows:
        client = str(client_id)
        cents = int(amount)
        days_overdue = (as_of - due_date).days
        bucket = _bucket(days_overdue)
        totals[bucket] += cents
        client_buckets[client][bucket] += cents
        client_totals[client] += cents
        if days_overdue > 0:
            client_overdue[client] += cents
            client_oldest[client] = max(client_oldest[client], days_overdue)
            client_ids[client].append(str(invoice_id))

    clients = [
        _client_aging(
            client_id,
            names=names,
            buckets=client_buckets[client_id],
            total_open=client_totals[client_id],
            total_overdue=client_overdue[client_id],
            oldest_days_overdue=client_oldest.get(client_id),
            overdue_invoice_ids=sorted(client_ids[client_id]),
        )
        for client_id in client_totals
    ]
    clients.sort(key=lambda row: (-row.total_overdue.cents, row.client_id))
    total_overdue = sum(client_overdue.values())
    return ReceivablesAging(
        as_of=as_of,
        not_due=money(totals["not_due"]),
        d1_30=money(totals["d1_30"]),
        d31_60=money(totals["d31_60"]),
        d61_90=money(totals["d61_90"]),
        d90_plus=money(totals["d90_plus"]),
        total_open=money(sum(client_totals.values())),
        total_overdue=money(total_overdue),
        clients=clients,
    )


def _bucket(days_overdue: int) -> Bucket:
    if days_overdue <= 0:
        return "not_due"
    if days_overdue <= 30:
        return "d1_30"
    if days_overdue <= 60:
        return "d31_60"
    if days_overdue <= 90:
        return "d61_90"
    return "d90_plus"


def _client_aging(
    client_id: str,
    *,
    names: dict[str, str],
    buckets: dict[Bucket, int],
    total_open: int,
    total_overdue: int,
    oldest_days_overdue: int | None,
    overdue_invoice_ids: list[str],
) -> ClientAging:
    return ClientAging(
        client_id=client_id,
        name=names.get(client_id, client_id),
        not_due=money(buckets["not_due"]),
        d1_30=money(buckets["d1_30"]),
        d31_60=money(buckets["d31_60"]),
        d61_90=money(buckets["d61_90"]),
        d90_plus=money(buckets["d90_plus"]),
        total_open=money(total_open),
        total_overdue=money(total_overdue),
        overdue_invoices=len(overdue_invoice_ids),
        oldest_days_overdue=oldest_days_overdue,
        overdue_invoice_ids=overdue_invoice_ids,
    )
