"""MCP prompts: guided month-end review and client health check."""

from __future__ import annotations

import re
from typing import Annotated

from mcp.server.mcpserver import MCPServer, UserMessage
from mcp.shared.exceptions import MCPError
from mcp.types import INVALID_PARAMS
from pydantic import Field

from pme_finance_mcp.periods import add_months, parse_month

_CLIENT_ID_RE = re.compile(r"^C\d{2}$")
Month = Annotated[str, Field(description="Month to review, in YYYY-MM format, e.g. 2026-03.")]
ClientId = Annotated[str, Field(description="Client id in the form C01 to C99, e.g. C07.")]


class PromptArgumentError(ValueError, MCPError):
    """Invalid prompt argument, reported to MCP clients as INVALID_PARAMS."""

    def __init__(self, message: str) -> None:
        MCPError.__init__(self, INVALID_PARAMS, message)


def _validate_month(month: str) -> None:
    try:
        parse_month(month)
    except ValueError as exc:
        raise PromptArgumentError(str(exc)) from exc


def _validate_client_id(client_id: str) -> None:
    if _CLIENT_ID_RE.fullmatch(client_id) is None:
        raise PromptArgumentError(
            f"invalid client_id {client_id!r}; expected C followed by two digits, e.g. C01"
        )


def register_prompts(server: MCPServer) -> None:
    """Register monthly_close_review and client_health_check."""

    @server.prompt()
    def monthly_close_review(month: Month) -> UserMessage:
        """Month-end close review: DRE, cash, anomalies and Fator R, then an executive summary."""
        _validate_month(month)
        anomaly_start = add_months(month, -5)
        text = (
            f"Run the month-end close for {month}. Call the tools in this exact order:\n"
            f"1. get_income_statement with start={month}, end={month}, group_by='total'.\n"
            f"2. get_cash_flow with start={month}, end={month}.\n"
            f"3. detect_anomalies with start={anomaly_start}, end={month}.\n"
            f"4. compute_fator_r with reference_month={month}.\n"
            "Then write an executive summary in Brazilian Portuguese covering the result and\n"
            "margin, cash and runway, the top 3 anomalies by impact in R$, the annex and Fator R,\n"
            "and 3 recommended actions. Quote only numbers returned by tools; do not calculate,\n"
            "estimate or invent figures.\n"
        )
        return UserMessage(text)

    @server.prompt()
    def client_health_check(client_id: ClientId) -> UserMessage:
        """Client health check: margin, overdue invoices, revenue share and a recommendation."""
        _validate_client_id(client_id)
        text = (
            f"Analyze client {client_id} over the whole available period. "
            "Call the tools in this order:\n"
            "1. list_available_periods to get the first and last months and confirm the client\n"
            f"   {client_id} exists.\n"
            "2. get_margin_by_client for the full range with top_n=50 to include every client.\n"
            "3. get_receivables_aging at the end of the range to list the client's open invoices.\n"
            "Report in Brazilian Portuguese: margin, overdue invoices, revenue dependency (share)\n"
            "and a recommendation (keep / renegotiate / reduce dependency).\n"
            "Use numbers only from tools: quote only numbers returned by tools; never compute or\n"
            "invent figures.\n"
        )
        return UserMessage(text)
