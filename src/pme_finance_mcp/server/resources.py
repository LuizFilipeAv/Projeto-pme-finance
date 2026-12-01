"""MCP resources. Implemented in card T3.2."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from pme_finance_mcp.server.runtime import Dataset


def register_resources(server: MCPServer, dataset: Dataset) -> None:
    """Register company://profile, company://data-dictionary and company://glossary."""
