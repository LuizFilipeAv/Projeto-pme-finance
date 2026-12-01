"""Unit tests for money primitives."""

from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pme_finance_mcp.money import Cents, format_brl, pct_of, ratio, sum_cents, to_cents, to_decimal


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("10.005"), 1000),
        (Decimal("10.015"), 1002),
        (Decimal("-0.005"), 0),
        (Decimal("1.234"), 123),
        (7, 700),
        ("12.345", 1234),
        ("-0.005", 0),
    ],
)
def test_to_cents_converts_with_bankers_rounding(value: Decimal | int | str, expected: int) -> None:
    assert to_cents(value) == expected


def test_to_cents_rejects_float() -> None:
    with pytest.raises(TypeError):
        to_cents(1.23)  # type: ignore[arg-type]


def test_to_cents_rejects_bool() -> None:
    with pytest.raises(TypeError):
        to_cents(True)


@pytest.mark.parametrize("value", ["abc", "", "NaN", "Infinity", Decimal("-Infinity")])
def test_to_cents_rejects_invalid_or_non_finite(value: str | Decimal) -> None:
    with pytest.raises(ValueError, match="money amount"):
        to_cents(value)


@pytest.mark.parametrize(
    ("cents", "expected"),
    [
        (1234567, "R$ 12.345,67"),
        (5, "R$ 0,05"),
        (-1234567, "-R$ 12.345,67"),
        (0, "R$ 0,00"),
        (100, "R$ 1,00"),
        (123456789012, "R$ 1.234.567.890,12"),
    ],
)
def test_format_brl_formats_with_integer_math(cents: int, expected: str) -> None:
    assert format_brl(cents) == expected


@pytest.mark.parametrize(
    ("cents", "pct", "expected"),
    [
        (100000, Decimal("0.155"), 15500),
        (1, Decimal("0.5"), 0),
        (3, Decimal("0.5"), 2),
    ],
)
def test_pct_of_applies_fraction_with_bankers_rounding(
    cents: int, pct: Decimal, expected: int
) -> None:
    assert pct_of(cents, pct) == expected


def test_ratio_returns_decimal_or_none() -> None:
    assert ratio(1, 3) == Decimal("0.333333")
    assert ratio(5, 0) is None


def test_sum_cents_sums_iterable() -> None:
    assert sum_cents([Cents(10), 20, Cents(-5)]) == 25


@given(st.integers(min_value=-10_000_000_000, max_value=10_000_000_000))
def test_to_cents_to_decimal_round_trip(cents: int) -> None:
    assert to_cents(to_decimal(cents)) == cents
