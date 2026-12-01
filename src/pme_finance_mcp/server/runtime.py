"""Shared runtime of the MCP layer: the loaded dataset, provenance and structured logs."""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar

import duckdb
import structlog
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError

from pme_finance_mcp.data.loader import connect, load_metadata
from pme_finance_mcp.models import AnalyticsError, AnalyticsResult, Provenance
from pme_finance_mcp.periods import PeriodError

T = TypeVar("T", bound=AnalyticsResult)


def configure_logging() -> None:
    """JSON logs on stderr (stdout is the MCP stdio channel)."""
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
    )


class Dataset:
    """The loaded dataset shared by every tool call."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.metadata = load_metadata(data_dir)
        self._conn = connect(data_dir)
        self.log = structlog.get_logger("pme_finance_mcp")

    def run(
        self, tool: str, params: dict[str, Any], fn: Callable[[duckdb.DuckDBPyConnection], T]
    ) -> T:
        """Run an analytics function, attach provenance, log it and map errors to tool errors."""
        started = time.perf_counter()
        cursor = self._conn.cursor()
        try:
            result = fn(cursor)
        except (AnalyticsError, PeriodError, ValueError, ValidationError) as exc:
            self._log(tool, params, started, error=str(exc))
            raise ToolError(str(exc)) from exc
        finally:
            cursor.close()
        result = result.model_copy(
            update={
                "provenance": Provenance(
                    tool=tool,
                    params=params,
                    computed_at=datetime.now(UTC).isoformat(timespec="seconds"),
                    data_version=self.metadata.data_version,
                )
            }
        )
        self._log(tool, params, started, size=len(result.model_dump_json()))
        return result

    def _log(self, tool: str, params: dict[str, Any], started: float, **extra: Any) -> None:
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        self.log.info("tool_call", tool=tool, params=params, duration_ms=duration_ms, **extra)
