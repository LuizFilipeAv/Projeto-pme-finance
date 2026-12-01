from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pme_finance_mcp.periods import (
    PeriodError,
    add_months,
    first_day,
    last_day,
    month_of,
    month_range,
    months_between,
    parse_month,
)


@pytest.mark.parametrize("bad", ["2026-13", "2026-00", "26-01", "2026/01", "2026-1", ""])
def test_parse_month_rejects_invalid(bad: str) -> None:
    with pytest.raises(PeriodError, match="YYYY-MM"):
        parse_month(bad)


def test_add_months_crosses_years() -> None:
    assert add_months("2025-11", 3) == "2026-02"
    assert add_months("2025-01", -1) == "2024-12"
    assert add_months("2026-03", -12) == "2025-03"


def test_month_range_is_inclusive() -> None:
    assert month_range("2025-11", "2026-02") == ["2025-11", "2025-12", "2026-01", "2026-02"]
    assert month_range("2026-05", "2026-05") == ["2026-05"]
    with pytest.raises(PeriodError):
        month_range("2026-05", "2026-04")


def test_month_boundaries() -> None:
    assert first_day("2026-02") == date(2026, 2, 1)
    assert last_day("2026-02") == date(2026, 2, 28)
    assert last_day("2028-02") == date(2028, 2, 29)
    assert month_of(date(2025, 12, 31)) == "2025-12"
    assert months_between("2025-01", "2026-12") == 23


@given(st.integers(min_value=-500, max_value=500))
def test_add_months_round_trip(delta: int) -> None:
    shifted = add_months("2025-06", delta)
    assert add_months(shifted, -delta) == "2025-06"
    assert months_between("2025-06", shifted) == delta
