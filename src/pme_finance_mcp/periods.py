"""Month arithmetic for `YYYY-MM` periods."""

from __future__ import annotations

import calendar
import re
from collections.abc import Iterator
from datetime import date

_MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


class PeriodError(ValueError):
    """Invalid month string or range."""


def parse_month(month: str) -> tuple[int, int]:
    """Parse `YYYY-MM` into (year, month)."""
    match = _MONTH_RE.match(month)
    if match is None:
        raise PeriodError(f"invalid month {month!r}; expected YYYY-MM, e.g. 2026-03")
    return int(match.group(1)), int(match.group(2))


def format_month(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def add_months(month: str, delta: int) -> str:
    """Shift a `YYYY-MM` month by `delta` months (may be negative)."""
    year, mon = parse_month(month)
    index = year * 12 + (mon - 1) + delta
    return format_month(index // 12, index % 12 + 1)


def month_range(start: str, end: str) -> list[str]:
    """Inclusive list of months from `start` to `end`."""
    if months_between(start, end) < 0:
        raise PeriodError(f"start {start} is after end {end}")
    return list(iter_months(start, months_between(start, end) + 1))


def iter_months(start: str, count: int) -> Iterator[str]:
    for offset in range(count):
        yield add_months(start, offset)


def months_between(start: str, end: str) -> int:
    """Number of months from `start` to `end` (0 when equal, negative when end is earlier)."""
    y1, m1 = parse_month(start)
    y2, m2 = parse_month(end)
    return (y2 * 12 + m2) - (y1 * 12 + m1)


def first_day(month: str) -> date:
    year, mon = parse_month(month)
    return date(year, mon, 1)


def last_day(month: str) -> date:
    year, mon = parse_month(month)
    return date(year, mon, calendar.monthrange(year, mon)[1])


def month_of(day: date) -> str:
    return format_month(day.year, day.month)
