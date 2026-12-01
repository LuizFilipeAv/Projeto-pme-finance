"""Every tool through a real MCP client (in memory), checked against the ground truth."""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from mcp.client import Client

from pme_finance_mcp.server.app import build_server

EXPECTED_TOOLS = {
    "list_available_periods",
    "get_income_statement",
    "get_cash_flow",
    "get_margin_by_client",
    "get_receivables_aging",
    "get_expense_breakdown",
    "detect_anomalies",
    "compute_fator_r",
    "simulate_scenario",
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client(demo_dir: Path) -> AsyncIterator[Client]:
    async with Client(build_server(demo_dir)) as connected:
        yield connected


async def call(client: Client, tool: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    result = await client.call_tool(tool, args or {})
    assert not result.is_error, result.content
    assert result.structured_content is not None
    return dict(result.structured_content)


@pytest.mark.anyio
async def test_all_tools_are_listed_with_schemas(client: Client) -> None:
    tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert set(tools) == EXPECTED_TOOLS
    for tool in tools.values():
        assert tool.description
        assert len(tool.description) > 80
        assert tool.output_schema is not None
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint


@pytest.mark.anyio
async def test_every_output_has_provenance(client: Client, demo_dir: Path) -> None:
    out = await call(client, "get_income_statement", {"start": "2026-01", "end": "2026-03"})
    provenance = out["provenance"]
    assert provenance["tool"] == "get_income_statement"
    assert provenance["params"] == {"start": "2026-01", "end": "2026-03", "group_by": "total"}
    assert len(provenance["data_version"]) == 12
    assert out["rows"][0]["gross_revenue"]["brl"].startswith("R$ ")


@pytest.mark.anyio
async def test_overview(client: Client) -> None:
    out = await call(client, "list_available_periods")
    assert (out["first_month"], out["last_month"]) == ("2025-01", "2026-12")
    assert len(out["months"]) == 24
    assert {c["client_id"] for c in out["clients"]} >= {"C01", "C07", "C11"}


@pytest.mark.anyio
async def test_planted_scenarios_through_tools(client: Client, demo_truth: dict[str, Any]) -> None:
    margin = await call(client, "get_margin_by_client", {"start": "2025-01", "end": "2026-12"})
    assert [c["client_id"] for c in margin["negative_margin_clients"]] == ["C07"]
    assert margin["largest_client_id"] == "C01"

    a3 = demo_truth["A3"]
    fator = await call(client, "compute_fator_r", {"reference_month": a3["month"]})
    assert fator["annex_changes"] == [{"month": a3["month"], "from_annex": "V", "to_annex": "III"}]
    assert fator["difference_vs_other"]["cents"] == a3["tax_delta_cents"]

    aging = await call(client, "get_receivables_aging")
    assert aging["clients"][0]["client_id"] == "C11"

    flow = await call(client, "get_cash_flow", {"start": "2025-01", "end": "2026-12"})
    assert flow["months_below_one_month_runway"] == [demo_truth["A6"]["month"]]

    anomalies = await call(client, "detect_anomalies", {"start": "2025-01", "end": "2026-12"})
    found = {(a["type"], a["month"]) for a in anomalies["anomalies"]}
    assert ("expense_spike", demo_truth["A2"]["month"]) in found
    assert "duplicate_expense" in {a["type"] for a in anomalies["anomalies"]}

    breakdown = await call(client, "get_expense_breakdown", {"period": "2026-05"})
    software = next(c for c in breakdown["categories"] if c["category"] == "software")
    assert software["amount"]["cents"] == demo_truth["A2"]["month_total_cents"]


@pytest.mark.anyio
async def test_simulation_reais_input(client: Client) -> None:
    out = await call(
        client,
        "simulate_scenario",
        {"start": "2026-01", "end": "2026-06", "add_monthly_payroll_reais": "1000"},
    )
    # +R$ 1.000/month for 6 months lowers the result by at least R$ 6.000 (tax may also move)
    assert (
        out["base"]["cost_of_services"]["cents"] + 600_000
        == (out["simulated"]["cost_of_services"]["cents"])
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("tool", "args", "message"),
    [
        ("get_cash_flow", {"start": "2024-01", "end": "2024-03"}, "outside the available data"),
        ("compute_fator_r", {"reference_month": "2026-13"}, "YYYY-MM"),
        (
            "simulate_scenario",
            {"start": "2026-01", "end": "2026-02", "drop_client_id": "C99"},
            "C99",
        ),
        ("get_margin_by_client", {"start": "2026-01", "end": "2026-02", "top_n": 0}, "top_n"),
    ],
)
async def test_predictable_errors_are_tool_errors(
    client: Client, tool: str, args: dict[str, Any], message: str
) -> None:
    result = await client.call_tool(tool, args)
    assert result.is_error
    text = " ".join(getattr(block, "text", "") for block in result.content)
    assert message in text
