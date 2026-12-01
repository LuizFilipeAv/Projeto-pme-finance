"""Dataset overview: available months, clients and expense categories."""

from __future__ import annotations

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from pme_finance_mcp.analytics.common import NON_OPERATING_CATEGORIES, available_months
from pme_finance_mcp.models import AnalyticsResult


class ClientRef(BaseModel):
    model_config = ConfigDict(frozen=True)

    client_id: str
    name: str
    segment: str
    status: str


class AvailablePeriods(AnalyticsResult):
    first_month: str | None = Field(description="First month with data (YYYY-MM).")
    last_month: str | None = Field(description="Last month with data (YYYY-MM).")
    months: list[str] = Field(description="Every month with data, ascending.")
    clients: list[ClientRef] = Field(description="Client ids accepted by other tools.")
    expense_categories: list[str] = Field(description="Operating expense categories.")


def available_periods(conn: duckdb.DuckDBPyConnection) -> AvailablePeriods:
    months = available_months(conn)
    clients = [
        ClientRef(client_id=str(cid), name=str(name), segment=str(seg), status=str(status))
        for cid, name, seg, status in conn.execute(
            "SELECT client_id, name, segment, status FROM clients ORDER BY client_id"
        ).fetchall()
    ]
    categories = [
        str(row[0])
        for row in conn.execute("SELECT DISTINCT category FROM expenses ORDER BY 1").fetchall()
        if row[0] not in NON_OPERATING_CATEGORIES
    ]
    return AvailablePeriods(
        first_month=months[0] if months else None,
        last_month=months[-1] if months else None,
        months=months,
        clients=clients,
        expense_categories=categories,
    )
