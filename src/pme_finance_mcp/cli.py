"""Command-line entry point."""

from enum import StrEnum
from pathlib import Path
from typing import Annotated

import anyio
import typer

from pme_finance_mcp import __version__
from pme_finance_mcp.config import ensure_demo_data, resolve_data_dir
from pme_finance_mcp.data.generator import generate as generate_dataset
from pme_finance_mcp.data.generator import write_dataset
from pme_finance_mcp.data.loader import connect, load_metadata
from pme_finance_mcp.data.scenarios import build_ground_truth, validate, write_ground_truth
from pme_finance_mcp.server.app import build_server
from pme_finance_mcp.server.catalog import render_catalog
from pme_finance_mcp.server.runtime import configure_logging
from pme_finance_mcp.site_export import (
    export_analytics,
    export_evals,
    export_server,
    write_site_data,
)

DEFAULT_PERIOD = ("2025-01", 24)


class Transport(StrEnum):
    stdio = "stdio"
    streamable_http = "streamable-http"


app = typer.Typer(
    help="pme-finance-mcp: MCP server for SME financial analysis.",
    no_args_is_help=True,
)


@app.callback()
def main() -> None:
    """MCP server for SME financial analysis."""


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


@app.command()
def generate(
    seed: Annotated[int, typer.Option(help="Random seed; same seed, same bytes.")] = 42,
    months: Annotated[int, typer.Option(min=1, max=120, help="Number of months.")] = 24,
    start: Annotated[str, typer.Option(help="First month, YYYY-MM.")] = "2025-01",
    out: Annotated[Path, typer.Option(help="Output directory.")] = Path("data"),
) -> None:
    """Generate the synthetic dataset, its ground truth and validate the planted scenarios."""
    dataset = generate_dataset(seed=seed, months=months, start_month=start)
    truth = build_ground_truth(dataset)
    validate(dataset, truth, scenarios=(start, months) == DEFAULT_PERIOD)
    data_version = write_dataset(dataset, out)
    write_ground_truth(truth, out)
    typer.echo(
        f"Wrote {len(dataset.invoices)} invoices, {len(dataset.expenses)} expenses and "
        f"{len(truth)} planted scenarios to {out} (data_version {data_version})."
    )


@app.command()
def serve(
    demo: Annotated[
        bool, typer.Option(help="Use the bundled demo dataset (generated on first run).")
    ] = False,
    data_dir: Annotated[Path | None, typer.Option(help="Dataset directory.")] = None,
    transport: Annotated[
        Transport, typer.Option(help="stdio for local clients, streamable-http for HTTP.")
    ] = Transport.stdio,
) -> None:
    """Run the MCP server."""
    configure_logging()
    try:
        directory = resolve_data_dir(data_dir, demo)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    build_server(directory).run(transport.value)


@app.command()
def catalog(
    out: Annotated[Path, typer.Option(help="Markdown file to write.")] = Path("docs/tools.md"),
) -> None:
    """Write the tool catalog rendered from the live server (demo dataset)."""
    server = build_server(ensure_demo_data())
    text = anyio.run(render_catalog, server)
    with out.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    typer.echo(f"Wrote {out}.")


@app.command("export-site")
def export_site(
    out: Annotated[Path, typer.Option(help="Output directory.")] = Path("web/public/data"),
) -> None:
    """Export the JSON files the static portfolio site reads (demo dataset)."""
    data_dir = ensure_demo_data()
    metadata = load_metadata(data_dir)
    conn = connect(data_dir)
    try:
        payloads = export_analytics(conn, metadata)
    finally:
        conn.close()
    payloads.update(anyio.run(export_server, build_server(data_dir)))
    payloads["evals.json"] = export_evals(
        Path("evals"), existing=out / "evals.json", notify=typer.echo
    )
    write_site_data(out, payloads)
    typer.echo(f"Wrote {len(payloads)} files to {out}: {', '.join(sorted(payloads))}.")


if __name__ == "__main__":
    app()
