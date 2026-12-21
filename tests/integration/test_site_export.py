"""The static site data follows docs/site-data.md and is deterministic."""

import json
from pathlib import Path

import duckdb
import pytest
from typer.testing import CliRunner

from pme_finance_mcp.cli import app
from pme_finance_mcp.data.loader import load_metadata
from pme_finance_mcp.server.app import build_server
from pme_finance_mcp.site_export import (
    COMPUTED_AT,
    export_analytics,
    export_evals,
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


def test_export_evals_without_reports_is_empty(tmp_path: Path) -> None:
    assert export_evals(tmp_path) == {"status": "empty"}


def test_export_evals_reads_the_latest_report_and_repeat_zero_traces(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    traces = tmp_path / "traces"
    reports.mkdir()
    traces.mkdir()
    report = {"traces_file": "traces/fake.jsonl", "models": ["fake-model"]}
    (reports / "20260101T000000Z.json").write_text(json.dumps(report), encoding="utf-8")
    trace = {
        "question_id": "q1",
        "question": "What is the margin?",
        "category": "clients",
        "model": "fake-model",
        "mode": "tools",
        "repeat": 0,
        "final_text": "x" * 5000,
        "tool_calls": [{"name": "get_margin_by_client", "arguments": {"start": "2025-01"}}],
        "numeric_correct": 2,
        "numeric_total": 3,
        "invented": ["R$ 1,00"],
    }
    repeat_one = {**trace, "repeat": 1, "final_text": "ignored"}
    (traces / "fake.jsonl").write_text(
        json.dumps(trace) + "\n" + json.dumps(repeat_one) + "\n", encoding="utf-8"
    )

    payload = export_evals(tmp_path)

    assert payload["status"] == "ready"
    assert payload["report"] == report
    exported = payload["traces"]
    assert isinstance(exported, list)
    assert len(exported) == 1
    entry = exported[0]
    assert entry["question_id"] == "q1"
    assert entry["question"] == "What is the margin?"
    assert entry["category"] == "clients"
    assert (entry["numeric_correct"], entry["numeric_total"]) == (2, 3)
    assert entry["invented"] == ["R$ 1,00"]
    assert entry["tool_calls"] == [
        {"name": "get_margin_by_client", "arguments": {"start": "2025-01"}}
    ]
    assert len(entry["final_text"]) == 4000


def test_export_site_writes_every_file_byte_identically(tmp_path: Path) -> None:
    runner = CliRunner()
    first = tmp_path / "first"
    second = tmp_path / "second"
    for out in (first, second):
        result = runner.invoke(app, ["export-site", "--out", str(out)])
        assert result.exit_code == 0, result.output
        assert "11 files" in result.stdout

    expected = {
        "meta.json",
        "income_monthly.json",
        "income_yearly.json",
        "cash_flow.json",
        "clients.json",
        "aging.json",
        "fator_r.json",
        "anomalies.json",
        "catalog.json",
        "tool_examples.json",
        "evals.json",
    }
    assert {path.name for path in first.iterdir()} == expected
    for name in expected:
        assert (first / name).read_bytes() == (second / name).read_bytes(), name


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


def _report_only(evals_dir: Path, report: dict[str, object]) -> None:
    (evals_dir / "reports").mkdir(parents=True)
    (evals_dir / "reports" / "r.json").write_text(json.dumps(report), encoding="utf-8")


def test_export_evals_without_traces_keeps_the_existing_traces(tmp_path: Path) -> None:
    report: dict[str, object] = {"traces_file": "traces/gone.jsonl", "models": ["m"]}
    _report_only(tmp_path / "evals", report)
    kept = [{"question_id": "q1"}, {"question_id": "q2"}]
    existing = tmp_path / "evals.json"
    existing.write_text(
        json.dumps({"status": "ready", "report": report, "traces": kept}), encoding="utf-8"
    )
    notices: list[str] = []

    payload = export_evals(tmp_path / "evals", existing=existing, notify=notices.append)

    assert payload == {"status": "ready", "report": report, "traces": kept}
    assert notices == ["No local traces; kept 2 traces from the existing evals.json."]


def test_export_evals_without_traces_drops_traces_of_another_report(tmp_path: Path) -> None:
    report: dict[str, object] = {"traces_file": "traces/gone.jsonl", "models": ["new"]}
    _report_only(tmp_path / "evals", report)
    existing = tmp_path / "evals.json"
    existing.write_text(
        json.dumps({"status": "ready", "report": {"models": ["old"]}, "traces": [{"a": 1}]}),
        encoding="utf-8",
    )
    notices: list[str] = []

    payload = export_evals(tmp_path / "evals", existing=existing, notify=notices.append)

    assert payload["traces"] == []
    assert len(notices) == 1
    assert notices[0].startswith("No local traces and no existing evals.json")


def test_export_evals_without_traces_or_existing_file_notifies(tmp_path: Path) -> None:
    _report_only(tmp_path / "evals", {"models": ["m"]})
    notices: list[str] = []

    payload = export_evals(
        tmp_path / "evals", existing=tmp_path / "missing.json", notify=notices.append
    )

    assert payload["traces"] == []
    assert len(notices) == 1


def test_export_evals_with_local_traces_ignores_the_existing_file(tmp_path: Path) -> None:
    evals_dir = tmp_path / "evals"
    report: dict[str, object] = {"traces_file": "traces/t.jsonl"}
    _report_only(evals_dir, report)
    (evals_dir / "traces").mkdir()
    trace = {"question_id": "q9", "model": "m", "mode": "tools", "repeat": 0}
    (evals_dir / "traces" / "t.jsonl").write_text(json.dumps(trace) + "\n", encoding="utf-8")
    existing = tmp_path / "evals.json"
    existing.write_text(
        json.dumps({"status": "ready", "report": report, "traces": [{"question_id": "old"}]}),
        encoding="utf-8",
    )
    notices: list[str] = []

    payload = export_evals(evals_dir, existing=existing, notify=notices.append)

    traces = payload["traces"]
    assert isinstance(traces, list)
    assert [entry["question_id"] for entry in traces] == ["q9"]
    assert notices == []
