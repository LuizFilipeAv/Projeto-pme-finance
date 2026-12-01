"""MCP prompts. Implemented in card T3.2."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer


def register_prompts(server: MCPServer) -> None:
    """Register monthly_close_review and client_health_check."""
