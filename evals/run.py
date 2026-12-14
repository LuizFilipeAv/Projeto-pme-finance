"""Run cached golden-set evals with a configured zero-cost provider."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, cast

import anyio
import typer
import yaml
from mcp.client import Client

from evals.golden import GoldenItem, load_golden
from evals.harness import (
    Mode,
    Trace,
    baseline_context,
    cache_key,
    run_baseline,
    run_with_tools,
    tool_specs,
)
from evals.llm import get_provider, load_config
from evals.llm.base import DailyLimitReachedError, Provider, ProviderUnavailableError
from evals.report import ReportError, write_report
from pme_finance_mcp.config import ensure_demo_data
from pme_finance_mcp.data.loader import load_metadata
from pme_finance_mcp.server.app import build_server

EVALS_DIR = Path(__file__).parent
CACHE_DIR = EVALS_DIR / ".cache" / "responses"
TRACES_DIR = EVALS_DIR / "traces"
REPORTS_DIR = EVALS_DIR / "reports"
DATA_DIR = EVALS_DIR / ".cache" / "demo"
THRESHOLDS_PATH = EVALS_DIR / "thresholds.yaml"

app = typer.Typer(add_completion=False)

# Exit codes: 0 = done, 1 = usage error such as --resume with nothing to resume,
# 2 = provider unavailable (for example Ollama is not running),
# 3 = daily free-tier limit reached (progress saved; run again with --resume).
EXIT_USAGE = 1
EXIT_UNAVAILABLE = 2
EXIT_DAILY_LIMIT = 3
EXIT_THRESHOLD = 4  # --check-report: a quality limit of evals/thresholds.yaml is broken


def check_thresholds(report: dict[str, Any], thresholds: dict[str, Any]) -> list[str]:
    """Quality gate: the problems found in the tools-mode groups of a report (empty = pass).

    Checks `min_numeric_accuracy_pct`, `max_invented_figures` and `min_tool_selection_pct` per
    tools group (a missing measurement fails), and `min_judge_score` only when a judge ran.
    """
    groups = [g for g in report["groups"] if g["mode"] == "tools"]
    if not groups:
        return ["No tools-mode results in the report."]
    problems: list[str] = []
    for g in groups:
        who = f"{g['model']} (tools)"
        for key, field in (
            ("min_numeric_accuracy_pct", "numeric_accuracy_pct"),
            ("min_tool_selection_pct", "tool_selection_pct"),
        ):
            value = g[field]
            if value is None:
                problems.append(f"{who}: {field} was not measured.")
            elif Decimal(value) < Decimal(str(thresholds[key])):
                problems.append(f"{who}: {field} {value} is below {key} {thresholds[key]}.")
        if g["invented_figures"] > thresholds["max_invented_figures"]:
            problems.append(
                f"{who}: {g['invented_figures']} invented figure(s); "
                f"max_invented_figures is {thresholds['max_invented_figures']}."
            )
        judge = g["judge_mean"]
        if judge is not None and Decimal(judge) < Decimal(str(thresholds["min_judge_score"])):
            problems.append(f"{who}: judge_mean {judge} is below min_judge_score.")
    return problems


def _gate(report_path: Path) -> int:
    report = json.loads(report_path.read_text("utf-8"))
    thresholds = yaml.safe_load(THRESHOLDS_PATH.read_text("utf-8"))
    problems = check_thresholds(report, thresholds)
    for problem in problems:
        typer.echo(f"FAIL: {problem}")
    if not problems:
        typer.echo("Quality gate passed.")
    return EXIT_THRESHOLD if problems else 0


def select(items: list[GoldenItem], subset: str) -> list[GoldenItem]:
    return [item for item in items if item.smoke] if subset == "smoke" else items


def _cache_path(
    item: GoldenItem, provider: Provider, mode: Mode, repeat: int, version: str
) -> Path:
    return (
        CACHE_DIR / f"{cache_key(item, provider.name, provider.model, mode, repeat, version)}.json"
    )


async def run_all(
    provider: Provider,
    modes: list[Mode],
    items: list[GoldenItem],
    repeat: int,
    concurrency: int,
    *,
    data_dir: Path | None = None,
) -> tuple[list[Trace], bool]:
    """Run each uncached trace once; return whether a daily free-tier limit stopped the run."""
    del concurrency  # Calls are deliberately serialized: one local CPU model is loaded at a time.
    demo_dir = data_dir or ensure_demo_data(DATA_DIR)
    data_version = load_metadata(demo_dir).data_version
    config = getattr(load_config(), provider.name)
    traces: list[Trace] = []
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    async with Client(build_server(demo_dir)) as mcp:
        tools = await tool_specs(mcp)
        tools_hash = hashlib.sha256(
            json.dumps([tool.model_dump(mode="json") for tool in tools], sort_keys=True).encode()
        ).hexdigest()[:12]
        for mode in modes:
            for item in items:
                for rep in range(repeat):
                    if mode == "tools":
                        version = f"{data_version}:{tools_hash}"
                    else:
                        version = f"{data_version}:baseline:{config.baseline_context_tokens}"
                    path = _cache_path(item, provider, mode, rep, version)
                    if path.is_file():
                        traces.append(
                            Trace.model_validate_json(path.read_text("utf-8")).model_copy(
                                update={"cached": True}
                            )
                        )
                        continue
                    try:
                        if mode == "tools":
                            trace = await run_with_tools(provider, mcp, tools, item, repeat=rep)
                        else:
                            context, truncated = baseline_context(
                                demo_dir, item, config.baseline_context_tokens
                            )
                            trace = await run_baseline(provider, context, item, repeat=rep)
                            trace.context_truncated = truncated
                    except DailyLimitReachedError:
                        return sorted(traces, key=_trace_key), True
                    if trace.error is None:
                        path.write_text(
                            trace.model_dump_json(indent=2), encoding="utf-8", newline="\n"
                        )
                    traces.append(trace)
                    typer.echo(
                        f"{provider.name}/{provider.model} {mode} {item.id} r{rep}: "
                        f"${trace.cost_usd} (${trace.estimated_cost_usd} estimated) "
                        f"{trace.latency_s}s"
                    )
    return sorted(traces, key=_trace_key), False


def _trace_key(trace: Trace) -> tuple[str, str, str, int]:
    return trace.model, trace.mode, trace.question_id, trace.repeat


def _write_traces(path: Path, traces: list[Trace]) -> None:
    path.write_text(
        "".join(trace.model_dump_json() + "\n" for trace in traces), encoding="utf-8", newline="\n"
    )


def _resume_paths(resume: bool) -> tuple[Path, Path]:
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    if resume:
        partials = sorted(TRACES_DIR.glob("*.partial"), key=lambda path: path.stat().st_mtime)
        if not partials:
            raise FileNotFoundError(
                "No partial run to resume in evals/traces; start without --resume."
            )
        marker = partials[-1]
        return marker.with_suffix(".jsonl"), marker
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return TRACES_DIR / f"{stamp}.jsonl", TRACES_DIR / f"{stamp}.partial"


def _unavailable_cause(exc: BaseException) -> ProviderUnavailableError | None:
    """Find a ProviderUnavailableError, also inside the exception groups of anyio task groups."""
    if isinstance(exc, ProviderUnavailableError):
        return exc
    if isinstance(exc, BaseExceptionGroup):
        for inner in exc.exceptions:
            found = _unavailable_cause(inner)
            if found is not None:
                return found
    return None


@app.command()
def main(  # noqa: PLR0917
    provider: Annotated[
        str, typer.Option(help="Provider name from evals/providers.yaml.")
    ] = "ollama",
    model: Annotated[str | None, typer.Option(help="Optional model override.")] = None,
    subset: Annotated[str, typer.Option(help="smoke or full.")] = "smoke",
    mode: Annotated[str, typer.Option(help="tools, baseline, or both.")] = "tools",
    repeat: Annotated[int, typer.Option(min=1, max=10)] = 1,
    concurrency: Annotated[int, typer.Option(min=1, max=16)] = 1,
    resume: Annotated[bool, typer.Option(help="Resume the newest partial run.")] = False,
    report: Annotated[
        bool, typer.Option("--report/--no-report", help="Write the report after a full run.")
    ] = True,
    check_report: Annotated[
        Path | None,
        typer.Option(help="Only check a report JSON against evals/thresholds.yaml (exit 4)."),
    ] = None,
) -> None:
    """Answer the golden set, write traces to evals/traces and, when done, the report."""
    if check_report is not None:
        raise typer.Exit(_gate(check_report))
    if subset not in {"smoke", "full"}:
        raise typer.BadParameter("subset must be smoke or full")
    if mode not in {"tools", "baseline", "both"}:
        raise typer.BadParameter("mode must be tools, baseline or both")
    try:
        out, marker = _resume_paths(resume)
    except FileNotFoundError as exc:
        typer.echo(str(exc))
        raise typer.Exit(EXIT_USAGE) from exc
    try:
        selected = get_provider(provider, model)
        modes: list[Mode] = ["tools", "baseline"] if mode == "both" else [cast(Mode, mode)]
        traces, limited = anyio.run(
            run_all, selected, modes, select(load_golden(), subset), repeat, concurrency
        )
    except (ProviderUnavailableError, BaseExceptionGroup) as exc:
        unavailable = _unavailable_cause(exc)
        if unavailable is None:
            raise
        typer.echo(f"Provider unavailable: {unavailable}")
        raise typer.Exit(EXIT_UNAVAILABLE) from unavailable
    _write_traces(out, traces)
    if limited:
        marker.touch()
        typer.echo(
            f"Daily free-tier limit reached; {len(traces)} traces saved to {out}; "
            "run again tomorrow with --resume"
        )
        raise typer.Exit(EXIT_DAILY_LIMIT)
    if marker.exists():
        marker.unlink()
    typer.echo(f"{len(traces)} traces -> {out}")
    if report:
        try:
            json_path, md_path = write_report(
                [out],
                data_dir=ensure_demo_data(DATA_DIR),
                reports_dir=REPORTS_DIR,
                traces_dir=TRACES_DIR,
            )
        except ReportError as exc:
            typer.echo(f"Report not written: {exc}")
            raise typer.Exit(EXIT_USAGE) from exc
        typer.echo(f"report -> {json_path}\n{md_path}")


if __name__ == "__main__":
    app()
