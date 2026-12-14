"""Provider-neutral golden-set harness."""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections import defaultdict
from csv import writer
from fractions import Fraction
from io import StringIO
from pathlib import Path
from typing import Any, Literal

import duckdb
from mcp.client import Client
from pydantic import BaseModel, Field

from evals.golden import GoldenItem
from evals.llm import load_config
from evals.llm.base import (
    DailyLimitReachedError,
    Message,
    Provider,
    ProviderError,
    ProviderUnavailableError,
    ToolSpec,
)
from evals.pricing import PRICES, Usage, cost_usd
from pme_finance_mcp.data.schema import TABLES
from pme_finance_mcp.server.app import INSTRUCTIONS

Mode = Literal["tools", "baseline"]
MAX_TURNS = 12
HARNESS_VERSION = "3"
ANSWER_RULES = (
    "Answer in Brazilian Portuguese, concisely. End with a fenced ```json block with exactly "
    "the requested keys. Money is reais with a dot decimal separator; percentages are percent "
    "units; months are YYYY-MM. If data is insufficient, return {}."
)
TOOLS_SYSTEM = INSTRUCTIONS + "\n" + ANSWER_RULES
BASELINE_SYSTEM = (
    "You are a financial analyst for a fictitious Brazilian digital agency. Raw data below uses "
    "integer cents; months are YYYY-MM. Answer only from this context."
)


class ToolCall(BaseModel):
    name: str
    arguments: dict[str, Any]
    output: str
    is_error: bool


class Trace(BaseModel):
    question_id: str
    model: str
    provider: str = ""
    mode: Mode
    repeat: int
    final_text: str = ""
    answer_json: dict[str, Any] | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    api_calls: int = 0
    stop_reason: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cost_usd: str = "0"
    estimated_cost_usd: str = "0"
    context_truncated: bool = False
    latency_s: float = 0.0
    error: str | None = None
    cached: bool = False


def user_prompt(item: GoldenItem) -> str:
    keys = "\n".join(f'- "{k}": {v.hint}' for k, v in item.values.items())
    return f"{item.question}\n\nKeys for the final JSON block:\n{keys or '{}'}"


_JSON_BLOCK = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)


def extract_answer_json(text: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(_JSON_BLOCK.findall(text)[-1])
    except (IndexError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _csv(conn: duckdb.DuckDBPyConnection, title: str, sql: str) -> str:
    result = conn.execute(sql)
    output = StringIO()
    csv = writer(output, lineterminator="\n")
    csv.writerow([column[0] for column in result.description])
    csv.writerows(result.fetchall())
    return f"\n## {title}\n{output.getvalue()}"


def _labor_section(conn: duckdb.DuckDBPyConnection) -> str:
    """Payroll cost of the hours each client consumed, summed per month and client.

    Aggregation rule (same for every question that needs ``get_margin_by_client``): the
    per-employee rows (employee x month, with a JSON hours map) are collapsed to one row per
    month and client. ``labor_cost_cents`` is the sum over employees of
    ``(gross + employer charges) / monthly_hours * hours_on_client``, rounded to cents per
    row; ``hours`` is the sum of allocated hours. Partner pro-labore has no hours and stays
    in "payroll per month". No margin is precomputed: revenue and direct expenses stay in
    their own sections, so the reader still has to subtract.
    """
    exact: dict[tuple[str, str], Fraction] = defaultdict(Fraction)
    hours: dict[tuple[str, str], int] = defaultdict(int)
    for month, gross, charges, monthly_hours, allocation in conn.execute(
        "SELECT month, gross_salary_cents, employer_charges_cents, monthly_hours, "
        "allocated_hours_by_client FROM payroll"
    ).fetchall():
        if int(monthly_hours) == 0:
            continue
        rate = Fraction(int(gross) + int(charges), int(monthly_hours))
        for client_id, client_hours in json.loads(str(allocation)).items():
            key = (str(month), str(client_id))
            exact[key] += rate * int(client_hours)
            hours[key] += int(client_hours)
    output = StringIO()
    csv = writer(output, lineterminator="\n")
    csv.writerow(["month", "client_id", "hours", "labor_cost_cents"])
    for key in sorted(exact):
        csv.writerow([key[0], key[1], hours[key], round(exact[key])])
    return f"\n## labor cost of allocated hours per month and client\n{output.getvalue()}"


def baseline_context(  # noqa: PLR0912
    data_dir: Path, item: GoldenItem, max_tokens: int | None
) -> tuple[str, bool]:
    """Build the no-tools baseline prompt; return ``(context, truncated)``.

    ``max_tokens=None`` (Gemini): every CSV in full. Otherwise (local model) the context holds
    only AGGREGATED inputs chosen by the tools the question needs: sums per month, per
    category, per client and month, plus the overdue-invoice list (client, dates, amount) and,
    for client margin, labor cost and hours per month and client (see ``_labor_section``).
    The rule is identical for every question of a category. Derived answers (margin, Fator R,
    aging buckets, anomalies) are never included. Sections that do not fit in
    ``max_tokens * 4`` characters are dropped and ``truncated`` is True.
    """
    header = (
        f"{BASELINE_SYSTEM}\nCompany: Ipê Studio Digital Ltda.; period: synthetic dataset; "
        f"money: integer cents.\n{ANSWER_RULES}"
    )
    tax = (Path(__file__).parents[1] / "src/pme_finance_mcp/tax/tables_2026.json").read_text(
        "utf-8"
    )
    definitions = (Path(__file__).parents[1] / "docs/data-model.md").read_text("utf-8")
    if max_tokens is None:
        parts = [header] + [
            f"\n## {t}.csv\n{(data_dir / f'{t}.csv').read_text('utf-8')}" for t in TABLES
        ]
        return "\n".join(
            [
                *parts,
                f"\n## metadata\n{(data_dir / 'metadata.json').read_text('utf-8')}",
                f"\n## tax tables\n{tax}",
                f"\n## definitions\n{definitions}",
            ]
        ), False
    conn = duckdb.connect()
    for table in TABLES:
        source = str(data_dir / f"{table}.csv").replace("'", "''")
        conn.execute(f"CREATE VIEW {table} AS SELECT * FROM read_csv_auto('{source}')")  # noqa: S608 - table is a module constant; the CSV path quotes are escaped
    wanted = set(item.expected_tools)
    sections: list[str] = []

    def add(title: str, sql: str) -> None:
        sections.append(_csv(conn, title, sql))

    if wanted & {"get_income_statement", "get_cash_flow", "compute_fator_r", "simulate_scenario"}:
        add(
            "revenue per month",
            "SELECT substr(CAST(issue_date AS VARCHAR),1,7) AS month, "
            "sum(amount_cents) AS revenue_cents FROM invoices GROUP BY 1 ORDER BY 1",
        )
    if wanted & {
        "get_income_statement",
        "get_cash_flow",
        "get_expense_breakdown",
        "detect_anomalies",
        "simulate_scenario",
    }:
        add(
            "expenses per month and category",
            "SELECT substr(CAST(date AS VARCHAR),1,7) AS month, category, "
            "sum(amount_cents) AS expense_cents FROM expenses GROUP BY 1,2 ORDER BY 1,2",
        )
    if wanted & {
        "get_income_statement",
        "get_cash_flow",
        "get_margin_by_client",
        "compute_fator_r",
        "simulate_scenario",
    }:
        add(
            "payroll per month",
            "SELECT month, sum(gross_salary_cents + employer_charges_cents + pro_labore_cents) "
            "AS payroll_cents FROM payroll GROUP BY 1 ORDER BY 1",
        )
    if "get_margin_by_client" in wanted:
        add(
            "revenue per client and month",
            "SELECT substr(CAST(issue_date AS VARCHAR),1,7) AS month, client_id, "
            "sum(amount_cents) AS revenue_cents FROM invoices GROUP BY 1,2 ORDER BY 1,2",
        )
        add(
            "allocated expenses",
            "SELECT substr(CAST(date AS VARCHAR),1,7) AS month, allocated_client_id AS client_id, "
            "sum(amount_cents) AS expense_cents FROM expenses "
            "WHERE allocated_client_id IS NOT NULL "
            "GROUP BY 1,2 ORDER BY 1,2",
        )
    if "get_receivables_aging" in wanted:
        add(
            "overdue invoices",
            "SELECT client_id, due_date, paid_date, amount_cents "
            "FROM invoices WHERE paid_date IS NULL OR paid_date > due_date "
            "ORDER BY due_date, client_id",
        )
    if "detect_anomalies" in wanted:
        add(
            "non-recurring expenses",
            "SELECT date, vendor, category, amount_cents FROM expenses "
            "WHERE NOT is_recurring ORDER BY date",
        )
    if wanted & {"get_cash_flow", "detect_anomalies"}:
        add("bank balance", "SELECT * FROM bank_balance ORDER BY date")
    if "get_cash_flow" in wanted:
        add(
            "cash received per month",
            "SELECT substr(CAST(paid_date AS VARCHAR), 1, 7) AS month, "
            "sum(paid_amount_cents) AS cash_received_cents FROM invoices "
            "WHERE paid_date IS NOT NULL "
            "GROUP BY 1 ORDER BY 1",
        )
        add(
            "recurring expenses per month",
            "SELECT substr(CAST(date AS VARCHAR), 1, 7) AS month, category, "
            "sum(amount_cents) AS expense_cents FROM expenses WHERE is_recurring GROUP BY 1, 2 "
            "ORDER BY 1, 2",
        )
        add("opening balance", "SELECT * FROM bank_balance ORDER BY date LIMIT 1")
    if "compute_fator_r" in wanted:
        add("prior history", "SELECT * FROM prior_history ORDER BY month")
        sections.append(f"\n## tax tables\n{tax}\n## definitions\n{definitions}")
    if "get_margin_by_client" in wanted:
        sections.append(_labor_section(conn))
    if "detect_anomalies" in wanted:
        add(
            "revenue per client",
            "SELECT client_id, sum(amount_cents) AS revenue_cents "
            "FROM invoices GROUP BY 1 ORDER BY 1",
        )
    chosen = [header]
    truncated = False
    for section in sections:
        if len("\n".join(chosen)) + len(section) > max_tokens * 4:
            truncated = True
            break
        chosen.append(section)
    return "\n".join(chosen), truncated


def cache_key(  # noqa: PLR0917
    item: GoldenItem,
    provider: str,
    model: str,
    mode: Mode,
    repeat: int,
    version: str,
) -> str:
    return hashlib.sha256(
        json.dumps(
            [HARNESS_VERSION, item.model_dump(mode="json"), provider, model, mode, repeat, version],
            sort_keys=True,
        ).encode()
    ).hexdigest()[:24]


def _costs(provider: Provider, usage: Usage) -> tuple[str, str]:
    entry = getattr(load_config(), provider.name)
    estimate = cost_usd(entry.estimate_price_as, usage) if entry.estimate_price_as in PRICES else 0
    return "0", str(estimate)


def _finish(trace: Trace, usage: Usage, started: float, text: str, provider: Provider) -> Trace:
    real, estimate = _costs(provider, usage)
    return trace.model_copy(
        update={
            "final_text": text,
            "answer_json": extract_answer_json(text),
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cost_usd": real,
            "estimated_cost_usd": estimate,
            "latency_s": round(time.perf_counter() - started, 3),
        }
    )


async def tool_specs(mcp: Client) -> list[ToolSpec]:
    return [
        ToolSpec(name=t.name, description=t.description or "", parameters=t.input_schema)
        for t in (await mcp.list_tools()).tools
    ]


async def run_with_tools(
    provider: Provider,
    mcp: Client,
    tools: list[ToolSpec],
    item: GoldenItem,
    *,
    repeat: int,
    max_tokens: int = 4096,
) -> Trace:
    trace = Trace(
        question_id=item.id,
        model=provider.model,
        provider=provider.name,
        mode="tools",
        repeat=repeat,
    )
    messages = [
        Message(role="system", content=TOOLS_SYSTEM),
        Message(role="user", content=user_prompt(item)),
    ]
    usage = Usage()
    started = time.perf_counter()
    final = ""
    try:
        for _ in range(MAX_TURNS):
            response = await provider.chat(messages, tools, max_tokens=max_tokens)
            usage += Usage(response.usage.input_tokens, response.usage.output_tokens)
            trace.api_calls += 1
            trace.stop_reason = response.stop
            final = response.text
            if not response.tool_calls:
                break
            messages.append(
                Message(role="assistant", content=response.text, tool_calls=response.tool_calls)
            )
            for call in response.tool_calls:
                result = await mcp.call_tool(call.name, call.arguments)
                output = (
                    json.dumps(result.structured_content, ensure_ascii=False)
                    if result.structured_content is not None
                    else " ".join(getattr(c, "text", "") for c in result.content)
                )
                trace.tool_calls.append(
                    ToolCall(
                        name=call.name,
                        arguments=call.arguments,
                        output=output,
                        is_error=result.is_error,
                    )
                )
                messages.append(
                    Message(role="tool", content=output, tool_call_id=call.id, name=call.name)
                )
        else:
            trace.error = f"stopped after {MAX_TURNS} turns"
    except (DailyLimitReachedError, ProviderUnavailableError):
        raise
    except ProviderError as exc:
        trace.error = str(exc)
    return _finish(trace, usage, started, final, provider)


async def run_baseline(
    provider: Provider, context: str, item: GoldenItem, *, repeat: int, max_tokens: int = 4096
) -> Trace:
    trace = Trace(
        question_id=item.id,
        model=provider.model,
        provider=provider.name,
        mode="baseline",
        repeat=repeat,
    )
    started = time.perf_counter()
    try:
        response = await provider.chat(
            [
                Message(role="system", content=context),
                Message(role="user", content=user_prompt(item)),
            ],
            [],
            max_tokens=max_tokens,
        )
        trace.api_calls = 1
        trace.stop_reason = response.stop
        return _finish(
            trace,
            Usage(response.usage.input_tokens, response.usage.output_tokens),
            started,
            response.text,
            provider,
        )
    except (DailyLimitReachedError, ProviderUnavailableError):
        raise
    except ProviderError as exc:
        trace.error = str(exc)
        return _finish(trace, Usage(), started, "", provider)
