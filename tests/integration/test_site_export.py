"""The static site data follows docs/site-data.md and is deterministic."""

from pathlib import Path

import duckdb
import pytest

from pme_finance_mcp.data.loader import load_metadata
from pme_finance_mcp.server.app import build_server
from pme_finance_mcp.site_export import (
    COMPUTED_AT,
    export_analytics,
    export_server,
    write_site_data,
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_analytics_payloads_follow_the_contract(
    tmp_path: Path, demo_dir: Path, demo_conn: duckdb.DuckDBPyConnection
) -> None:
    payloads = export_analytics(demo_conn, load_metadata(demo_dir))

    assert set(payloads) == {
        "meta.json",
        "income_monthly.json",
        "income_yearly.json",
        "cash_flow.json",
        "clients.json",
        "aging.json",
        "fator_r.json",
        "anomalies.json",
    }

    meta = payloads["meta.json"]
    assert isinstance(meta, dict)
    assert (meta["first_month"], meta["last_month"]) == ("2025-01", "2026-12")

    monthly = payloads["income_monthly.json"]
    assert isinstance(monthly, dict)
    assert len(monthly["rows"]) == 24

    clients = payloads["clients.json"]
    assert isinstance(clients, dict)
    negative = clients["negative_margin_clients"]
    assert isinstance(negative, list)
    assert negative[0]["client_id"] == "C07"

    fator_r = payloads["fator_r.json"]
    assert isinstance(fator_r, dict)
    assert len(fator_r["annex_changes"]) == 1

    yearly = payloads["income_yearly.json"]
    assert isinstance(yearly, dict)
    assert set(yearly) == {"2025", "2026"}

    for name, payload in payloads.items():
        assert isinstance(payload, dict), name
        assert "provenance" not in payload, name


@pytest.mark.anyio
async def test_server_payloads_follow_the_contract(demo_dir: Path) -> None:
    payloads = await export_server(build_server(demo_dir))

    catalog = payloads["catalog.json"]
    assert isinstance(catalog, dict)
    assert len(catalog["tools"]) == 9
    assert len(catalog["resources"]) == 3
    assert len(catalog["prompts"]) == 2

    examples = payloads["tool_examples.json"]
    assert isinstance(examples, list)
    assert len(examples) == 9
    for example in examples:
        assert set(example) == {"tool", "arguments", "output"}
        output = example["output"]
        assert isinstance(output, dict)
        provenance = output["provenance"]
        assert isinstance(provenance, dict)
        assert provenance["computed_at"] == COMPUTED_AT


def test_write_site_data_is_deterministic(
    tmp_path: Path, demo_conn: duckdb.DuckDBPyConnection, demo_dir: Path
) -> None:
    payloads = export_analytics(demo_conn, load_metadata(demo_dir))
    first = tmp_path / "first"
    second = tmp_path / "second"
    write_site_data(first, payloads)
    write_site_data(second, payloads)

    assert sorted(path.name for path in first.iterdir()) == sorted(payloads)
    for name in payloads:
        assert (first / name).read_bytes() == (second / name).read_bytes()
