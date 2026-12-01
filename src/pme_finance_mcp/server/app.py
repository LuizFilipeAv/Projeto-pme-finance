"""MCP server factory."""

from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer

from pme_finance_mcp import __version__
from pme_finance_mcp.server.prompts import register_prompts
from pme_finance_mcp.server.resources import register_resources
from pme_finance_mcp.server.runtime import Dataset
from pme_finance_mcp.server.tools import register_tools

INSTRUCTIONS = """\
Financial analysis tools for a small Brazilian digital agency (fictitious, synthetic data) taxed
under Simples Nacional. Every number is computed by deterministic code: never compute, estimate
or invent figures yourself. Call a tool, then quote its numbers (the `brl` fields are already
formatted). Months are YYYY-MM and ranges are inclusive. Call list_available_periods first when
you do not know the months, client ids or expense categories. If no tool answers the question
(forecasts, macroeconomics, other companies), say the data does not contain it.
"""


def build_server(data_dir: Path) -> MCPServer:
    """Create the MCP server with tools, resources and prompts bound to `data_dir`."""
    dataset = Dataset(data_dir)
    server = MCPServer(
        "pme-finance",
        title="PME Finance",
        instructions=INSTRUCTIONS,
        version=__version__,
    )
    register_tools(server, dataset)
    register_resources(server, dataset)
    register_prompts(server)
    return server
