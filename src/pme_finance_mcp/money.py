"""Money primitives for pme-finance-mcp.

All monetary values are represented as integer cents (`Cents`). Decimal is used
only at conversion/display/percentage boundaries. Floats are rejected.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from typing import NewType

Cents = NewType("Cents", int)

_CENT = Decimal("1")
_TWO_PLACES = Decimal("0.01")
_SIX_PLACES = Decimal("0.000001")


def to_cents(value: Decimal | int | str) -> Cents:
    """Convert a reais value to integer cents using ROUND_HALF_EVEN."""
    if isinstance(value, float):
        raise TypeError("float is not allowed for money; use Decimal, int, or str")
    if isinstance(value, bool):
        raise TypeError("bool is not allowed for money; use Decimal, int, or str")
    if isinstance(value, int):
        return Cents(value * 100)
    try:
        amount = value if isinstance(value, Decimal) else Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"not a valid money amount: {value!r}") from exc
    if not amount.is_finite():
        raise ValueError(f"money amount must be finite: {value!r}")
    cents = (amount * 100).quantize(_CENT, rounding=ROUND_HALF_EVEN)
    return Cents(int(cents))


def to_decimal(cents: Cents | int) -> Decimal:
    """Return the exact reais value quantized to 2 decimal places."""
    return (Decimal(int(cents)) / Decimal(100)).quantize(_TWO_PLACES)


def format_brl(cents: Cents | int) -> str:
    """Format integer cents as Brazilian Real currency."""
    value = int(cents)
    sign = "-" if value < 0 else ""
    abs_cents = abs(value)
    reais, centavos = divmod(abs_cents, 100)
    reais_str = _format_thousands(reais)
    return f"{sign}R$ {reais_str},{centavos:02d}"


def _format_thousands(value: int) -> str:
    digits = str(value)
    groups: list[str] = []
    while digits:
        groups.append(digits[-3:])
        digits = digits[:-3]
    return ".".join(reversed(groups))


def pct_of(cents: Cents | int, pct: Decimal) -> Cents:
    """Apply a fractional percentage to cents with ROUND_HALF_EVEN."""
    result = (Decimal(int(cents)) * pct).quantize(_CENT, rounding=ROUND_HALF_EVEN)
    return Cents(int(result))


def ratio(numerator: int, denominator: int) -> Decimal | None:
    """Return numerator/denominator rounded to 6 places, or None if denominator is 0."""
    if denominator == 0:
        return None
    value = Decimal(numerator) / Decimal(denominator)
    return value.quantize(_SIX_PLACES, rounding=ROUND_HALF_EVEN)


def sum_cents(values: Iterable[Cents | int]) -> Cents:
    """Sum monetary cent values."""
    return Cents(sum(int(value) for value in values))
