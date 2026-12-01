"""Groundedness: every figure in the prose must come from a tool output."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from evals.harness import Trace

_JSON_FENCE = re.compile(r"```json\s*\{.*?\}\s*```", re.DOTALL | re.IGNORECASE)
_MONEY = re.compile(
    r"""
    (?P<pre>[+-])?
    \s*R\$\s*
    (?P<post>[+-])?
    \s*
    (?P<num>
        \d{1,3}(?:\.\d{3})+(?:,\d+)?
        |\d+\.\d{2}(?!\d)
        |\d+(?:,\d+)?
    )
    (?![.,]\d)
    (?P<scale>\s*(?:milhões|milhão|milhoes|milhao|mil|mi))?
    \b
    """,
    re.IGNORECASE | re.VERBOSE,
)
_PCT = re.compile(r"(?P<sign>[+-])?\s*(?P<num>\d+(?:[.,]\d+)?)\s*%")
_JSON_MONEY_TOLERANCE = Decimal("0.005")
_HALF = Decimal("0.5")
_HUNDRED = Decimal(100)
_ONE = Decimal(1)


class Figure(BaseModel):
    """A monetary value or percentage written in the answer's prose."""

    model_config = ConfigDict(frozen=True)

    raw: str
    value: Decimal
    kind: Literal["brl", "pct"]
    tolerance: Decimal


class ProvenanceResult(BaseModel):
    """How many answer figures could be traced back to a source value."""

    model_config = ConfigDict(frozen=True)

    figures: int
    grounded: int
    ungrounded: list[str]
    invented_rate: Decimal | None


def _scale_multiplier(scale: str | None) -> Decimal:
    if not scale:
        return _ONE
    if scale.strip().casefold() == "mil":
        return Decimal(1000)
    return Decimal(1_000_000)


def _brl_number(num: str) -> tuple[Decimal, Decimal]:
    """Return (value, half unit of the last displayed digit) for a BRL literal."""
    if "," in num:
        integer_part, decimal_part = num.rsplit(",", 1)
        integer_part = integer_part.replace(".", "")
        value = Decimal(integer_part + "." + decimal_part)
        return value, Decimal(1).scaleb(-len(decimal_part)) * _HALF
    if "." in num:
        if num.count(".") == 1:
            left, right = num.split(".")
            if len(right) == 2:
                return Decimal(num), Decimal("0.01") * _HALF
            if len(right) == 3 and len(left) <= 3:
                return Decimal(left + right), _HALF
            return Decimal(num), Decimal(1).scaleb(-len(right)) * _HALF
        return Decimal(num.replace(".", "")), _HALF
    return Decimal(num), _HALF


def _figure_from_money(match: re.Match[str]) -> Figure:
    value, half = _brl_number(match.group("num"))
    multiplier = _scale_multiplier(match.group("scale"))
    value *= multiplier
    half *= multiplier
    negative = "-" in (match.group("pre"), match.group("post"))
    return Figure(
        raw=match.group(0).strip(),
        value=-value if negative else value,
        kind="brl",
        tolerance=half,
    )


def _figure_from_pct(match: re.Match[str]) -> Figure:
    num = match.group("num").replace(",", ".")
    value = Decimal(num)
    if match.group("sign") == "-":
        value = -value
    decimals = len(num.split(".", 1)[1]) if "." in num else 0
    return Figure(
        raw=match.group(0).strip(),
        value=value,
        kind="pct",
        tolerance=Decimal(1).scaleb(-decimals) * _HALF,
    )


def extract_figures(text: str) -> list[Figure]:
    prose = _JSON_FENCE.sub("", text)
    found: list[tuple[int, Figure]] = []
    for match in _MONEY.finditer(prose):
        found.append((match.start(), _figure_from_money(match)))
    for match in _PCT.finditer(prose):
        found.append((match.start(), _figure_from_pct(match)))
    found.sort(key=lambda pair: pair[0])
    return [figure for _, figure in found]


def _parse_string_value(text: str) -> Decimal | None:
    stripped = text.strip()
    if not stripped:
        return None
    try:
        value = Decimal(stripped)
    except InvalidOperation:
        value = None
    if value is not None and value.is_finite():
        return value
    match = _MONEY.search(stripped)
    if match is not None:
        return _figure_from_money(match).value
    return None


def _json_decimal(value: object) -> Decimal | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, str):
        return _parse_string_value(value)
    return None


def answer_figures(trace: Trace) -> list[Figure]:
    figures = extract_figures(trace.final_text)
    for key, value in (trace.answer_json or {}).items():
        if not key.endswith(("_brl", "_pct")):
            continue
        parsed = _json_decimal(value)
        if parsed is None:
            continue
        kind: Literal["brl", "pct"] = "brl" if key.endswith("_brl") else "pct"
        figures.append(
            Figure(raw=str(value), value=parsed, kind=kind, tolerance=_JSON_MONEY_TOLERANCE)
        )
    return figures


def _collect(node: object, values: set[Decimal]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            _collect(value, values)
            if isinstance(key, str) and (key == "cents" or key.endswith("_cents")):
                parsed = _json_decimal(value)
                if parsed is not None:
                    values.add(parsed / _HUNDRED)
    elif isinstance(node, list):
        for item in node:
            _collect(item, values)
    else:
        parsed = _json_decimal(node)
        if parsed is not None:
            values.add(parsed)


def tool_values(trace: Trace) -> set[Decimal]:
    values: set[Decimal] = set()
    for call in trace.tool_calls:
        try:
            payload: Any = json.loads(call.output)
        except (json.JSONDecodeError, TypeError):
            continue
        _collect(payload, values)
    return values


def _is_grounded(figure: Figure, source: Decimal) -> bool:
    if abs(figure.value - source) <= figure.tolerance:
        return True
    return abs(abs(figure.value) - abs(source)) <= figure.tolerance


def check_provenance(trace: Trace, sources: set[Decimal]) -> ProvenanceResult:
    figures = answer_figures(trace)
    ungrounded = [
        figure.raw
        for figure in figures
        if not any(_is_grounded(figure, source) for source in sources)
    ]
    if figures:
        rate = (Decimal(len(ungrounded)) / Decimal(len(figures))).quantize(Decimal("0.0001"))
    else:
        rate = None
    return ProvenanceResult(
        figures=len(figures),
        grounded=len(figures) - len(ungrounded),
        ungrounded=ungrounded,
        invented_rate=rate,
    )
