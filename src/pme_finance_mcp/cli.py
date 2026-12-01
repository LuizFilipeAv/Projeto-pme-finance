"""Command-line entry point."""

import typer

from pme_finance_mcp import __version__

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


if __name__ == "__main__":
    app()
