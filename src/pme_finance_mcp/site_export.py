"""Export analytics results as JSON files for the static portfolio site."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
from mcp.client import Client
from mcp.server.mcpserver import MCPServer

from pme_finance_mcp.analytics.anomalies import detect_anomalies
from pme_finance_mcp.analytics.cashflow import cash_flow
from pme_finance_mcp.analytics.clients import margin_by_client
from pme_finance_mcp.analytics.common import available_months
from pme_finance_mcp.analytics.dre import income_statement
from pme_finance_mcp.analytics.fator_r import fator_r_report
from pme_finance_mcp.analytics.receivables import receivables_aging
from pme_finance_mcp.data.loader import Metadata

DISCLAIMER = "Fictitious company with synthetic data. Educational, not tax advice."
COMPUTED_AT = "2026-01-01T00:00:00+00:00"

TOOL_EXAMPLES: tuple[tuple[str, dict[str, object]], ...] = (
    ("list_available_periods", {}),
    ("get_income_statement", {"start": "2026-01", "end": "2026-03"}),
    ("get_cash_flow", {"start": "2026-01", "end": "2026-03"}),
    (
        "get_margin_by_client",
        {"start": "2025-01", "end": "2026-12", "top_n": 3},
    ),
    ("get_receivables_aging", {}),
    ("get_expense_breakdown", {"period": "2026-05"}),
    ("detect_anomalies", {"start": "2026-01", "end": "2026-06"}),
    ("compute_fator_r", {"reference_month": "2026-07"}),
    ("simulate_scenario", {"start": "2026-01", "end": "2026-06", "price_change_pct": "5"}),
)


def _dump(model: Any) -> dict[str, object]:
    payload: dict[str, object] = model.model_dump(mode="json", exclude={"provenance"})
    return payload


def export_analytics(conn: duckdb.DuckDBPyConnection, metadata: Metadata) -> dict[str, object]:
    """Export the analytics payloads that describe the demo dataset."""
    months = available_months(conn)
    first_month, last_month = months[0], months[-1]

    yearly: dict[str, object] = {}
    for year in sorted({month[:4] for month in months}):
        year_months = [month for month in months if month.startswith(year)]
        statement = income_statement(conn, year_months[0], year_months[-1], group_by="total")
        yearly[year] = _dump(statement)

    return {
        "meta.json": {
            "company": dict(metadata.company),
            "first_month": first_month,
            "last_month": last_month,
            "data_version": metadata.data_version,
            "disclaimer": DISCLAIMER,
        },
        "income_monthly.json": _dump(
            income_statement(conn, first_month, last_month, group_by="month")
        ),
        "income_yearly.json": yearly,
        "cash_flow.json": _dump(cash_flow(conn, first_month, last_month)),
        "clients.json": _dump(margin_by_client(conn, first_month, last_month, top_n=50)),
        "aging.json": _dump(receivables_aging(conn)),
        "fator_r.json": _dump(fator_r_report(conn, last_month)),
        "anomalies.json": _dump(detect_anomalies(conn, first_month, last_month, "medium")),
    }


async def export_server(server: MCPServer) -> dict[str, object]:
    """Export the live catalog and one real call per tool, with a fixed timestamp."""
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
        resources = (await client.list_resources()).resources
        prompts = (await client.list_prompts()).prompts
        examples = [
            {
                "tool": name,
                "arguments": arguments,
                "output": _example_output(
                    (await client.call_tool(name, arguments)).structured_content
                ),
            }
            for name, arguments in TOOL_EXAMPLES
        ]

    catalog = {
        "tools": [
            {
                "name": tool.name,
                "title": tool.title,
                "description": tool.description,
                "input_schema": tool.input_schema,
                "output_schema": tool.output_schema,
                "read_only": tool.annotations is not None and bool(tool.annotations.read_only_hint),
            }
            for tool in tools
        ],
        "resources": [
            {
                "uri": str(resource.uri),
                "name": resource.name,
                "mime_type": resource.mime_type,
                "description": resource.description,
            }
            for resource in resources
        ],
        "prompts": [
            {
                "name": prompt.name,
                "description": prompt.description,
                "arguments": [
                    {
                        "name": argument.name,
                        "description": argument.description,
                        "required": bool(argument.required),
                    }
                    for argument in (prompt.arguments or [])
                ],
            }
            for prompt in prompts
        ],
    }
    return {"catalog.json": catalog, "tool_examples.json": examples}


def _example_output(structured: dict[str, Any] | None) -> dict[str, object]:
    if structured is None:
        return {}
    output: dict[str, object] = json.loads(json.dumps(structured))
    provenance = output.get("provenance")
    if isinstance(provenance, dict):
        provenance["computed_at"] = COMPUTED_AT
    return output


def write_site_data(out: Path, payloads: dict[str, object]) -> None:
    """Write every payload as deterministic UTF-8 JSON with LF line endings."""
    out.mkdir(parents=True, exist_ok=True)
    for name, payload in payloads.items():
        text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        with (out / name).open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
