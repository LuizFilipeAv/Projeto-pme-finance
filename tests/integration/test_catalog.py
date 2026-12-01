"""The committed docs/tools.md matches the live server and lists every tool and resource."""

from pathlib import Path

import pytest

from pme_finance_mcp.server.app import build_server
from pme_finance_mcp.server.catalog import render_catalog

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_TOOLS = (
    "list_available_periods",
    "get_income_statement",
    "get_cash_flow",
    "get_margin_by_client",
    "get_receivables_aging",
    "get_expense_breakdown",
    "detect_anomalies",
    "compute_fator_r",
    "simulate_scenario",
)
EXPECTED_RESOURCES = (
    "company://profile",
    "company://data-dictionary",
    "company://glossary",
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_committed_catalog_matches_live_server(demo_dir: Path) -> None:
    rendered = await render_catalog(build_server(demo_dir))
    committed = (REPO_ROOT / "docs" / "tools.md").read_bytes().decode("utf-8")
    assert rendered == committed, "docs/tools.md is stale: run `pme-finance-mcp catalog`"


@pytest.mark.anyio
async def test_catalog_lists_every_tool_and_resource(demo_dir: Path) -> None:
    rendered = await render_catalog(build_server(demo_dir))
    for tool in EXPECTED_TOOLS:
        assert f"### {tool}\n" in rendered
    for uri in EXPECTED_RESOURCES:
        assert f"`{uri}`" in rendered
