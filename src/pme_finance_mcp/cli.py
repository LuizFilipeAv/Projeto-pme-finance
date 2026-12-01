"""Command-line entry point."""

from pathlib import Path
from typing import Annotated

import typer

from pme_finance_mcp import __version__
from pme_finance_mcp.data.generator import generate as generate_dataset
from pme_finance_mcp.data.generator import write_dataset
from pme_finance_mcp.data.scenarios import build_ground_truth, validate, write_ground_truth

DEFAULT_PERIOD = ("2025-01", 24)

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


if __name__ == "__main__":
    app()
