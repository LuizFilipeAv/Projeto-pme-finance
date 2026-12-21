"""Export analytics results as JSON files for the static portfolio site."""

from __future__ import annotations

import json
from collections.abc import Callable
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


def export_evals(
    evals_dir: Path,
    existing: Path | None = None,
    notify: Callable[[str], None] | None = None,
) -> dict[str, object]:
    """Export the newest eval report and its repeat-0 traces, or an honest empty state.

    Scored traces are gitignored, so a clean checkout (CI) has none. When there are no local
    traces and ``existing`` (the committed ``evals.json``) holds the same report, its traces are
    kept instead of being dropped; ``notify`` receives a one-line notice either way.
    """
    reports = sorted((evals_dir / "reports").glob("*.json"))
    if not reports:
        return {"status": "empty"}

    report_path = max(reports, key=lambda path: (path.stat().st_mtime, path.name))
    report: object = json.loads(report_path.read_text(encoding="utf-8"))
    report_payload = report if isinstance(report, dict) else {}
    traces_path = _traces_path(evals_dir, report_payload)
    if traces_path is not None:
        traces = _load_traces(traces_path)
    else:
        traces = _kept_traces(existing, report_payload, notify)
    return {"status": "ready", "report": report_payload, "traces": traces}


def _kept_traces(
    existing: Path | None,
    report: dict[str, object],
    notify: Callable[[str], None] | None,
) -> list[dict[str, object]]:
    kept: list[dict[str, object]] = []
    if existing is not None and existing.is_file():
        try:
            previous: object = json.loads(existing.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = None
        if isinstance(previous, dict) and previous.get("report") == report:
            raw = previous.get("traces")
            if isinstance(raw, list):
                kept = [entry for entry in raw if isinstance(entry, dict)]
    if notify is not None:
        if kept:
            notify(f"No local traces; kept {len(kept)} traces from the existing evals.json.")
        else:
            notify(
                "No local traces and no existing evals.json for this report: "
                "evals.json has no traces."
            )
    return kept


def _traces_path(evals_dir: Path, report: dict[str, object]) -> Path | None:
    value = report.get("traces_file")
    if isinstance(value, str) and value:
        candidate = Path(value)
        candidates = [candidate]
        if not candidate.is_absolute():
            candidates += [
                evals_dir / candidate,
                evals_dir.parent / candidate,
                evals_dir / "traces" / candidate.name,
            ]
        for path in candidates:
            if path.is_file():
                return path
    traces = sorted((evals_dir / "traces").glob("*.jsonl"))
    if not traces:
        return None
    return max(traces, key=lambda path: (path.stat().st_mtime, path.name))


def _load_traces(path: Path) -> list[dict[str, object]]:
    selected: dict[tuple[str, str, str], dict[str, object]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            raw: object = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(raw, dict) or _int(raw.get("repeat")) != 0:
            continue
        entry = _trace_entry(raw)
        key = (str(entry["question_id"]), str(entry["model"]), str(entry["mode"]))
        selected.setdefault(key, entry)
    return [selected[key] for key in sorted(selected)]


def _trace_entry(trace: dict[str, Any]) -> dict[str, object]:
    tool_calls: list[dict[str, object]] = [
        {
            "name": str(call.get("name", "")),
            "arguments": call.get("arguments") if isinstance(call.get("arguments"), dict) else {},
        }
        for call in trace.get("tool_calls", [])
        if isinstance(call, dict)
    ]
    invented = trace.get("invented")
    return {
        "question_id": str(trace.get("question_id") or ""),
        "question": str(trace.get("question") or ""),
        "category": str(trace.get("category") or ""),
        "model": str(trace.get("model") or ""),
        "mode": str(trace.get("mode") or ""),
        "final_text": str(trace.get("final_text") or "")[:4000],
        "tool_calls": tool_calls,
        "numeric_correct": _int(trace.get("numeric_correct")),
        "numeric_total": _int(trace.get("numeric_total")),
        "invented": invented if isinstance(invented, list) else [],
    }


def _int(value: object) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return 0
    return 0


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
