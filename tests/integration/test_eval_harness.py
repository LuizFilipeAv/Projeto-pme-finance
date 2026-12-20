"""The provider-neutral eval tool loop against the real MCP server."""

import csv
import json
import re
from collections.abc import AsyncIterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from mcp.client import Client

from evals.golden import load_golden
from evals.harness import (
    baseline_context,
    extract_answer_json,
    run_baseline,
    run_with_tools,
    tool_specs,
    user_prompt,
)
from evals.llm import load_config
from evals.llm.base import ChatResponse, Message, ProviderError, ToolCall, ToolSpec, Usage
from evals.report import score_all
from evals.score import summarize_group
from pme_finance_mcp.server.app import build_server


class FakeProvider:
    name = "ollama"
    model = "qwen3:4b"

    def __init__(self, script: list[ChatResponse]) -> None:
        self.script = script
        self.requests: list[list[Message]] = []

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> ChatResponse:
        self.requests.append(messages)
        return self.script[len(self.requests) - 1]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def mcp(demo_dir: Path) -> AsyncIterator[Client]:
    async with Client(build_server(demo_dir)) as client:
        yield client


@pytest.mark.anyio
async def test_loop_runs_tools_and_records_usage(mcp: Client) -> None:
    item = next(item for item in load_golden() if item.category == "fator_r")
    answer = '{"month": "2026-07", "tax_difference_brl": -6393.68}'
    final = f"Mudou em julho de 2026.\n```json\n{answer}\n```"
    fake = FakeProvider(
        [
            ChatResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="tu_1",
                        name="compute_fator_r",
                        arguments={"reference_month": "2026-12"},
                    )
                ],
                stop="tool_calls",
                usage=Usage(input_tokens=1_000, output_tokens=100),
                latency_s=0,
            ),
            ChatResponse(
                text=final,
                stop="end",
                usage=Usage(input_tokens=1_000, output_tokens=100),
                latency_s=0,
            ),
        ]
    )
    trace = await run_with_tools(fake, mcp, await tool_specs(mcp), item, repeat=0)
    assert [call.name for call in trace.tool_calls] == ["compute_fator_r"]
    assert '"annex_changes"' in trace.tool_calls[0].output
    assert trace.answer_json == {"month": "2026-07", "tax_difference_brl": -6393.68}
    assert (trace.api_calls, trace.input_tokens, trace.output_tokens) == (2, 2_000, 200)
    assert trace.cost_usd == "0"
    assert trace.estimated_cost_usd == "0.000300"
    result = fake.requests[1][-1]
    assert (result.role, result.tool_call_id, result.name) == ("tool", "tu_1", "compute_fator_r")
    assert "Keys for the final JSON block" in user_prompt(item)


class TimingOutProvider:
    name = "ollama"
    model = "qwen3:4b-instruct"

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> ChatResponse:
        raise ProviderError("Ollama request timed out after 600s (timeout_s=600)")


@pytest.mark.anyio
async def test_timed_out_call_becomes_an_error_trace_in_both_modes(
    mcp: Client, demo_dir: Path
) -> None:
    item = load_golden()[0]
    tools_trace = await run_with_tools(TimingOutProvider(), mcp, [], item, repeat=0)
    baseline_trace = await run_baseline(TimingOutProvider(), "context", item, repeat=0)

    for trace in (tools_trace, baseline_trace):
        assert trace.error is not None
        assert "timed out" in trace.error
        assert trace.final_text == ""
    group = summarize_group("m", "tools", score_all([tools_trace], load_golden(), demo_dir))
    assert group.errors == 1
    assert group.numeric_accuracy_pct == "0.00"


def test_extract_answer_json_takes_the_last_valid_block() -> None:
    text = 'a\n```json\n{"x": 1}\n```\nb\n```json\n{"x": 2}\n```'
    assert extract_answer_json(text) == {"x": 2}
    assert extract_answer_json("no block") is None
    assert extract_answer_json("```json\n{oops}\n```") is None


def test_baseline_context_is_budgeted_and_has_fator_r_inputs(demo_dir: Path) -> None:
    item = next(item for item in load_golden() if item.category == "fator_r")
    context, truncated = baseline_context(demo_dir, item, 8_000)
    assert len(context) <= 32_000
    assert not truncated
    assert "## prior history" in context
    assert "## tax tables" in context
    assert "## overdue invoices" not in context

    tiny, was_truncated = baseline_context(demo_dir, item, 20)
    assert was_truncated
    assert len(tiny) < len(context)


def test_baseline_context_is_full_for_gemini(demo_dir: Path) -> None:
    item = load_golden()[0]
    context, truncated = baseline_context(demo_dir, item, None)
    assert not truncated
    assert "## invoices.csv" in context
    assert "## definitions" in context


def test_configured_budgets_ollama_aggregated_gemini_full(demo_dir: Path) -> None:
    config = load_config()
    assert config.ollama.baseline_context_tokens == 8_000
    assert config.gemini.baseline_context_tokens is None
    full_invoices = (demo_dir / "invoices.csv").read_text("utf-8")
    for item in load_golden():
        local, truncated = baseline_context(demo_dir, item, config.ollama.baseline_context_tokens)
        assert len(local) <= 8_000 * 4, item.id  # ~4 characters per token
        assert not truncated, item.id
        assert full_invoices not in local  # aggregated by month, not the raw table
        free, free_truncated = baseline_context(
            demo_dir, item, config.gemini.baseline_context_tokens
        )
        assert not free_truncated
        assert full_invoices in free  # the complete CSV


LOCAL_BUDGET = 8_000


def _context(demo_dir: Path, item_id: str) -> str:
    item = next(item for item in load_golden() if item.id == item_id)
    context, truncated = baseline_context(demo_dir, item, LOCAL_BUDGET)
    assert not truncated
    return context


def test_every_golden_question_fits_the_local_budget_untruncated(demo_dir: Path) -> None:
    largest = 0
    for item in load_golden():
        context, truncated = baseline_context(demo_dir, item, LOCAL_BUDGET)
        assert not truncated, item.id
        largest = max(largest, len(context))
    assert largest <= LOCAL_BUDGET * 4


@pytest.mark.parametrize("item_id", ["q012", "q013", "q014", "q015", "q016", "q017", "q040"])
def test_margin_questions_keep_the_tables_they_need(demo_dir: Path, item_id: str) -> None:
    context = _context(demo_dir, item_id)
    for title in (
        "## revenue per client and month",
        "## allocated expenses",
        "## labor cost of allocated hours per month and client",
        "## payroll per month",
    ):
        assert title in context, (item_id, title)
    # Hand-checked rows from the demo data: C01 has revenue in 2025-01 and allocated hours.
    revenue = context.split("## revenue per client and month")[1].split("\n## ")[0]
    assert "2026-12,C" in revenue
    labor = context.split("## labor cost of allocated hours per month and client")[1]
    assert "month,client_id,hours,labor_cost_cents" in labor
    assert "2026-01,C" in labor


def test_q040_has_overdue_invoices_of_the_client(demo_dir: Path) -> None:
    context = _context(demo_dir, "q040")
    overdue = context.split("## overdue invoices")[1].split("\n## ")[0]
    assert "client_id,due_date,paid_date,amount_cents" in overdue
    assert ",C11," not in overdue  # client id is column 0, not an inner field
    assert any(line.startswith("C11,") for line in overdue.splitlines())


def test_labor_hours_sum_matches_payroll_allocations(demo_dir: Path) -> None:
    """q016 expects 1316 hours for one client in 2026: the aggregate must keep them deducible."""
    context = _context(demo_dir, "q016")
    labor = context.split("## labor cost of allocated hours per month and client")[1]
    rows = [line.split(",") for line in labor.splitlines()[2:] if line.count(",") == 3]
    total = sum(int(r[2]) for r in rows if r[0].startswith("2026") and r[1] == "C09")
    assert total > 0
    assert sum(int(r[2]) for r in rows) == sum(
        sum(json.loads(a).values())
        for a in (r["allocated_hours_by_client"] for r in _payroll_rows(demo_dir))
        if a
    )


def _payroll_rows(demo_dir: Path) -> list[dict[str, str]]:
    with (demo_dir / "payroll.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


DERIVED_KEYS = {
    "margin_brl",
    "margin_pct",
    "revenue_share_pct",
    "allocated_cost_brl",
    "operating_margin_pct",
    "change_pct",
    "change_brl",
    "tax_difference_brl",
    "fator_r_pct",
    "effective_rate_pct",
    "payroll_gap_brl",
    "result_difference_brl",
    "above_mean_brl",
    "runway_months",
}


def test_no_derived_expected_value_appears_in_the_context(demo_dir: Path) -> None:
    checked = 0
    for item in load_golden():
        context, _ = baseline_context(demo_dir, item, LOCAL_BUDGET)
        for key, expected in item.values.items():
            if key not in DERIVED_KEYS:
                continue
            value = Decimal(expected.value)
            needles = {f"{value:.2f}", str(value.normalize())}
            if expected.kind == "brl":
                needles.add(str(int(value * 100)))
            for needle in needles:
                tokens = set(re.split(r"[^0-9.\-]+", context))
                assert needle not in tokens, (item.id, key, needle)
            checked += 1
    assert checked >= 15
