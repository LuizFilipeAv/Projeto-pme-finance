"""Numeric check: compare the answer's JSON block with the golden expected values."""

from __future__ import annotations

import unicodedata
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, ConfigDict

from evals.golden import ExpectedValue, GoldenItem, ValueKind
from evals.harness import Trace

_NUMERIC_KINDS = frozenset({"brl", "pct", "number"})
_MIN_TOLERANCE = Decimal("0.01")


class KeyResult(BaseModel):
    """One expected key compared against the answer."""

    model_config = ConfigDict(frozen=True)

    key: str
    kind: ValueKind
    expected: str
    got: str | None
    ok: bool
    reason: str


class NumericResult(BaseModel):
    """Outcome of the numeric check for one golden item."""

    model_config = ConfigDict(frozen=True)

    applicable: bool
    keys: list[KeyResult]
    correct: int
    total: int
    all_correct: bool
    score: Decimal | None


def _clean(raw: str) -> str:
    text = raw.strip().replace("\u00a0", " ")
    for token in ("R$", "%"):
        text = text.replace(token, "")
    return text.replace(" ", "")


def _parse_decimal_string(raw: str) -> Decimal | None:
    """Parse a JSON-style or Brazilian-formatted number (never via float)."""
    text = _clean(raw)
    if not text:
        return None
    sign = Decimal("-1") if "-" in text else Decimal("1")
    text = text.replace("+", "").replace("-", "")
    if not text:
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    elif text.count(".") > 1:
        text = text.replace(".", "")
    elif text.count(".") == 1:
        left, right = text.split(".")
        if len(right) == 3 and 1 <= len(left) <= 3 and left[0] != "0":
            text = left + right
    try:
        return sign * Decimal(text)
    except InvalidOperation:
        return None


def _to_decimal(value: object) -> Decimal | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, str):
        return _parse_decimal_string(value)
    return None


def _normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.strip().casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _tolerance(expected: Decimal, tolerance_pct: str) -> Decimal:
    relative = abs(expected) * Decimal(tolerance_pct) / Decimal(100)
    return max(relative, _MIN_TOLERANCE)


def _check_numeric_key(
    key: str, expected: ExpectedValue, raw: object, tolerance_pct: str
) -> KeyResult:
    expected_decimal = _parse_decimal_string(expected.value)
    got_decimal = _to_decimal(raw)
    if expected_decimal is None or got_decimal is None:
        return KeyResult(
            key=key,
            kind=expected.kind,
            expected=expected.value,
            got=str(raw),
            ok=False,
            reason="unparsable",
        )
    tolerance = _tolerance(expected_decimal, tolerance_pct)
    ok = abs(got_decimal - expected_decimal) <= tolerance
    return KeyResult(
        key=key,
        kind=expected.kind,
        expected=expected.value,
        got=str(raw),
        ok=ok,
        reason="ok" if ok else "outside tolerance",
    )


def _check_key(
    key: str, expected: ExpectedValue, answer: dict[str, object], tolerance_pct: str
) -> KeyResult:
    if key not in answer:
        return KeyResult(
            key=key,
            kind=expected.kind,
            expected=expected.value,
            got=None,
            ok=False,
            reason="missing",
        )
    raw = answer[key]
    if expected.kind in _NUMERIC_KINDS:
        return _check_numeric_key(key, expected, raw, tolerance_pct)
    if expected.kind == "int":
        got_decimal = _to_decimal(raw)
        expected_decimal = _parse_decimal_string(expected.value)
        ok = got_decimal is not None and expected_decimal is not None
        ok = ok and got_decimal == expected_decimal
        return KeyResult(
            key=key,
            kind=expected.kind,
            expected=expected.value,
            got=str(raw),
            ok=ok,
            reason="ok" if ok else "mismatch",
        )
    ok = _normalize_text(str(raw)) == _normalize_text(expected.value)
    return KeyResult(
        key=key,
        kind=expected.kind,
        expected=expected.value,
        got=str(raw),
        ok=ok,
        reason="ok" if ok else "mismatch",
    )


def check_numeric(item: GoldenItem, trace: Trace) -> NumericResult:
    if not item.values:
        return NumericResult(
            applicable=False,
            keys=[],
            correct=0,
            total=0,
            all_correct=True,
            score=None,
        )
    if trace.answer_json is None:
        keys = [
            KeyResult(
                key=key,
                kind=expected.kind,
                expected=expected.value,
                got=None,
                ok=False,
                reason="no JSON block",
            )
            for key, expected in item.values.items()
        ]
    else:
        answer: dict[str, object] = dict(trace.answer_json)
        keys = [
            _check_key(key, expected, answer, item.tolerance_pct)
            for key, expected in item.values.items()
        ]
    total = len(keys)
    correct = sum(1 for result in keys if result.ok)
    score = (Decimal(correct) / Decimal(total)).quantize(Decimal("0.0001"))
    return NumericResult(
        applicable=True,
        keys=keys,
        correct=correct,
        total=total,
        all_correct=correct == total,
        score=score,
    )
