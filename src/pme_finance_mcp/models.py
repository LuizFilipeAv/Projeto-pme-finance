"""Shared Pydantic building blocks for analytics inputs and outputs."""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from pme_finance_mcp.money import format_brl

_TWO_PLACES = Decimal("0.01")


class Money(BaseModel):
    """A monetary amount: exact integer cents plus Brazilian formatting for display."""

    model_config = ConfigDict(frozen=True)

    cents: int = Field(description="Exact amount in integer cents (R$ 1,00 = 100).")
    brl: str = Field(description='Formatted amount, e.g. "R$ 12.345,67".')


def money(cents: int) -> Money:
    return Money(cents=cents, brl=format_brl(cents))


def pct(numerator: int, denominator: int) -> Decimal | None:
    """Ratio in percent units, 2 places, half-even; None when the denominator is 0."""
    if denominator == 0:
        return None
    value = Decimal(numerator) * 100 / Decimal(denominator)
    return value.quantize(_TWO_PLACES, rounding=ROUND_HALF_EVEN)


def pct_from_fraction(fraction: Decimal) -> Decimal:
    """Convert a fraction (0.2573) to percent units with 2 places (25.73)."""
    return (fraction * 100).quantize(_TWO_PLACES, rounding=ROUND_HALF_EVEN)


class Provenance(BaseModel):
    """Where a tool result came from. Filled by the MCP layer, never by analytics."""

    model_config = ConfigDict(frozen=True)

    tool: str
    params: dict[str, Any]
    computed_at: str
    data_version: str


class AnalyticsResult(BaseModel):
    """Base class of every analytics output."""

    model_config = ConfigDict(frozen=True)

    provenance: Provenance | None = Field(
        default=None, description="Tool name, parameters, timestamp and dataset version."
    )


class AnalyticsError(Exception):
    """Predictable error the MCP layer turns into a tool error with a helpful message."""


class PeriodOutOfRangeError(AnalyticsError):
    """A requested month is outside the available data."""


class NotFoundError(AnalyticsError):
    """An id (client, category) does not exist."""
