"""Run the golden set: python -m evals.run --model claude-opus-5-5 --subset smoke --repeat 3

Costs money (Anthropic API). Answers are cached by (question, model, mode, repeat, tool
descriptions, data version) in evals/.cache, so re-running only pays for what changed.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import anthropic
import anyio
import typer
from anthropic.types import ToolParam
from mcp.client import Client

from evals.golden import GoldenItem, load_golden
from evals.harness import (
    Mode,
    Trace,
    baseline_context,
    cache_key,
    run_baseline,
    run_with_tools,
    tool_params,
)
from evals.pricing import PRICES
from pme_finance_mcp.config import ensure_demo_data
from pme_finance_mcp.data.loader import load_metadata
from pme_finance_mcp.server.app import build_server

EVALS_DIR = Path(__file__).parent
CACHE_DIR = EVALS_DIR / ".cache" / "responses"
TRACES_DIR = EVALS_DIR / "traces"
DATA_DIR = EVALS_DIR / ".cache" / "demo"

app = typer.Typer(add_completion=False)


def select(items: list[GoldenItem], subset: str) -> list[GoldenItem]:
    return [item for item in items if item.smoke] if subset == "smoke" else items


async def run_all(
    models: list[str], modes: list[Mode], items: list[GoldenItem], repeat: int, concurrency: int
) -> list[Trace]:
    data_dir = ensure_demo_data(DATA_DIR)
    data_version = load_metadata(data_dir).data_version
    context = baseline_context(data_dir)
    api = anthropic.AsyncAnthropic(max_retries=4)
    traces: list[Trace] = []
    limiter = anyio.Semaphore(concurrency)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    async with Client(build_server(data_dir)) as mcp:
        tools = await tool_params(mcp)
        tools_hash = hashlib.sha256(json.dumps(tools, sort_keys=True).encode()).hexdigest()[:12]

        async def one(
            item: GoldenItem, model: str, mode: Mode, rep: int, tools: list[ToolParam]
        ) -> None:
            version = f"{data_version}:{tools_hash if mode == 'tools' else 'baseline'}"
            path = CACHE_DIR / f"{cache_key(item, model, mode, rep, version)}.json"
            if path.is_file():
                trace = Trace.model_validate_json(path.read_text("utf-8"))
                traces.append(trace.model_copy(update={"cached": True}))
                return
            async with limiter:
                try:
                    if mode == "tools":
                        trace = await run_with_tools(api, mcp, tools, item, model=model, repeat=rep)
                    else:
                        trace = await run_baseline(api, context, item, model, rep)
                except anthropic.APIError as exc:
                    trace = Trace(
                        question_id=item.id, model=model, mode=mode, repeat=rep, error=str(exc)
                    )
            if trace.error is None:
                path.write_text(trace.model_dump_json(indent=2), encoding="utf-8")
            traces.append(trace)
            typer.echo(f"{model} {mode} {item.id} r{rep}: ${trace.cost_usd} {trace.latency_s}s")

        async with anyio.create_task_group() as group:
            for model in models:
                for mode in modes:
                    for item in items:
                        for rep in range(repeat):
                            group.start_soon(one, item, model, mode, rep, tools)
    return sorted(traces, key=lambda t: (t.model, t.mode, t.question_id, t.repeat))


@app.command()
def main(
    model: Annotated[list[str], typer.Option(help="Model id; repeat the flag to compare.")],
    subset: Annotated[str, typer.Option(help="smoke (10 questions) or full.")] = "smoke",
    mode: Annotated[str, typer.Option(help="tools, baseline or both.")] = "tools",
    repeat: Annotated[int, typer.Option(min=1, max=10)] = 1,
    concurrency: Annotated[int, typer.Option(min=1, max=16)] = 4,
) -> None:
    """Answer the golden set and write traces to evals/traces/<timestamp>.jsonl."""
    unknown = [m for m in model if m not in PRICES]
    if unknown:
        raise typer.BadParameter(f"no price for {unknown}; add it to evals/pricing.py")
    modes: list[Mode] = ["tools", "baseline"] if mode == "both" else [mode]  # type: ignore[list-item]
    items = select(load_golden(), subset)
    traces = anyio.run(run_all, model, modes, items, repeat, concurrency)
    TRACES_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = TRACES_DIR / f"{stamp}.jsonl"
    out.write_text("".join(t.model_dump_json() + "\n" for t in traces), encoding="utf-8")
    typer.echo(f"{len(traces)} traces -> {out}")


if __name__ == "__main__":
    app()
