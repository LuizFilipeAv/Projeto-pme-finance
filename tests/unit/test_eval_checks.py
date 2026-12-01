"""Unit tests for the deterministic eval checks, built from hand-made traces."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import pytest

from evals.checks.numeric import check_numeric
from evals.checks.provenance import (
    answer_figures,
    check_provenance,
    extract_figures,
    tool_values,
)
from evals.checks.tool_selection import check_tool_selection
from evals.golden import ExpectedValue, GoldenItem, ValueKind
from evals.harness import ToolCall, Trace


def _expected(kind: ValueKind, value: str) -> ExpectedValue:
    return ExpectedValue(kind=kind, value=value, hint="hint")


def _item(
    values: dict[str, ExpectedValue],
    *,
    tolerance_pct: str = "0.5",
    tools: list[str] | None = None,
) -> GoldenItem:
    return GoldenItem(
        id="q-test",
        category="dre",
        question="pergunta",
        values=values,
        tolerance_pct=tolerance_pct,
        expected_tools=tools or [],
        rubric="rubric",
    )


def _trace(
    *,
    answer_json: dict[str, Any] | None = None,
    final_text: str = "",
    tool_calls: list[ToolCall] | None = None,
) -> Trace:
    return Trace(
        question_id="q-test",
        model="test-model",
        mode="tools",
        repeat=0,
        final_text=final_text,
        answer_json=answer_json,
        tool_calls=tool_calls or [],
    )


def _call(name: str, output: str = "{}", *, is_error: bool = False) -> ToolCall:
    return ToolCall(name=name, arguments={}, output=output, is_error=is_error)


def test_check_numeric_tolerance_edges() -> None:
    item = _item({"revenue_brl": _expected("brl", "1000.00")})

    within = check_numeric(item, _trace(answer_json={"revenue_brl": 1005.0}))
    assert within.keys[0].ok is True
    assert within.correct == 1
    assert within.all_correct is True
    assert within.score == Decimal("1.0000")

    outside = check_numeric(item, _trace(answer_json={"revenue_brl": 1005.02}))
    assert outside.keys[0].ok is False
    assert outside.keys[0].reason == "outside tolerance"
    assert outside.correct == 0
    assert outside.all_correct is False
    assert outside.score == Decimal("0.0000")


def test_check_numeric_parses_brazilian_strings() -> None:
    item = _item(
        {
            "revenue_brl": _expected("brl", "6393.68"),
            "profit_brl": _expected("brl", "-6393.68"),
            "margin_pct": _expected("pct", "29.11"),
        }
    )
    trace = _trace(
        answer_json={
            "revenue_brl": "R$ 6.393,68",
            "profit_brl": "-6.393,68",
            "margin_pct": "29,11%",
        }
    )
    result = check_numeric(item, trace)
    assert result.all_correct is True
    assert {result_key.key: result_key.reason for result_key in result.keys} == {
        "revenue_brl": "ok",
        "profit_brl": "ok",
        "margin_pct": "ok",
    }


def test_check_numeric_integer_and_text() -> None:
    item = _item(
        {
            "hours": _expected("int", "1316"),
            "client": _expected("text", "Contábil Alfa"),
        }
    )
    trace = _trace(answer_json={"hours": 1316, "client": "  contabil alfa  "})
    result = check_numeric(item, trace)
    assert result.keys[0].ok is True
    assert result.keys[1].ok is True

    wrong = check_numeric(item, _trace(answer_json={"hours": 1317, "client": "Outra"}))
    assert wrong.keys[0].ok is False
    assert wrong.keys[1].ok is False
    assert wrong.correct == 0


def test_check_numeric_missing_key_and_no_json_block() -> None:
    item = _item({"revenue_brl": _expected("brl", "1000")})

    missing = check_numeric(item, _trace(answer_json={}))
    assert missing.keys[0].got is None
    assert missing.keys[0].reason == "missing"

    absent = check_numeric(item, _trace(answer_json=None))
    assert absent.keys[0].reason == "no JSON block"
    assert absent.correct == 0
    assert absent.total == 1


def test_check_numeric_not_applicable_without_expected_values() -> None:
    result = check_numeric(_item({}), _trace(answer_json=None))
    assert result.applicable is False
    assert result.keys == []
    assert result.total == 0
    assert result.all_correct is True
    assert result.score is None


@pytest.mark.parametrize(
    ("text", "value", "tolerance"),
    [
        ("R$ 12.345,67", "12345.67", "0.005"),
        ("R$12.345", "12345", "0.5"),
        ("-R$ 6.393,68", "-6393.68", "0.005"),
        ("R$ -6.393,68", "-6393.68", "0.005"),
        ("R$ 1,2 mil", "1200", "50"),
        ("R$ 1,5 milhão", "1500000", "50000"),
        ("R$ 2,5 milhões", "2500000", "50000"),
        ("R$ 3 mi", "3000000", "500000"),
        ("R$ 6393.68", "6393.68", "0.005"),
        ("R$ 6,4 mil", "6400", "50"),
    ],
)
def test_extract_money_figures(text: str, value: str, tolerance: str) -> None:
    figures = extract_figures(text)
    assert len(figures) == 1
    figure = figures[0]
    assert figure.kind == "brl"
    assert figure.raw == text
    assert figure.value == Decimal(value)
    assert figure.tolerance == Decimal(tolerance)


@pytest.mark.parametrize(
    ("text", "value", "tolerance"),
    [
        ("29,11%", "29.11", "0.005"),
        ("29.11 %", "29.11", "0.005"),
        ("28%", "28", "0.5"),
        ("-15,5%", "-15.5", "0.05"),
    ],
)
def test_extract_percentage_figures(text: str, value: str, tolerance: str) -> None:
    figures = extract_figures(text)
    assert len(figures) == 1
    figure = figures[0]
    assert figure.kind == "pct"
    assert figure.raw == text
    assert figure.value == Decimal(value)
    assert figure.tolerance == Decimal(tolerance)


def test_extract_figures_ignores_plain_numbers_and_malformed_brl() -> None:
    assert extract_figures("Em 2025, 3 meses e 10 dias.") == []
    assert extract_figures("R$ 6.393.68") == []


def test_extract_figures_ignores_json_blocks() -> None:
    text = 'A receita foi R$ 1.000,00.\n```json\n{"note": "R$ 999,00"}\n```'
    figures = extract_figures(text)
    assert [figure.value for figure in figures] == [Decimal("1000.00")]


def test_answer_figures_includes_json_keys() -> None:
    trace = _trace(
        final_text="A margem foi 29,11%.",
        answer_json={"revenue_brl": 1000.5, "margin_pct": "29.11", "month": "2025-01"},
    )
    figures = answer_figures(trace)
    assert [figure.kind for figure in figures] == ["pct", "brl", "pct"]
    assert figures[1].value == Decimal("1000.5")
    assert all(figure.tolerance == Decimal("0.005") for figure in figures[1:])


def test_tool_values_from_nested_json() -> None:
    payload = {
        "total_cents": 123456,
        "margin": 25.73,
        "items": [{"value_cents": 100}],
        "formatted": "R$ 12.345,67",
        "cents": 500,
        "note": "no numbers",
    }
    values = tool_values(_trace(tool_calls=[_call("tool", json.dumps(payload))]))
    assert values == {
        Decimal(123456),
        Decimal("1234.56"),
        Decimal("25.73"),
        Decimal(100),
        Decimal(1),
        Decimal("12345.67"),
        Decimal(500),
        Decimal(5),
    }


def test_tool_values_skips_non_json_output() -> None:
    trace = _trace(tool_calls=[_call("broken", "Error: boom")])
    assert tool_values(trace) == set()


def test_check_provenance_sign_case_and_rounding() -> None:
    trace = _trace(final_text="A economia foi R$ 6.393,68, cerca de R$ 6,4 mil.")
    result = check_provenance(trace, {Decimal("-6393.68")})
    assert result.figures == 2
    assert result.grounded == 2
    assert result.ungrounded == []
    assert result.invented_rate == Decimal("0.0000")


def test_check_provenance_ungrounded_and_rate() -> None:
    trace = _trace(final_text="Receita R$ 1.000,00 e margem 10%.")
    result = check_provenance(trace, {Decimal("1000.00"), Decimal(5)})
    assert result.figures == 2
    assert result.grounded == 1
    assert result.ungrounded == ["10%"]
    assert result.invented_rate == Decimal("0.5000")


def test_check_provenance_no_figures_has_no_rate() -> None:
    result = check_provenance(_trace(final_text="Sem números aqui."), set())
    assert result.figures == 0
    assert result.grounded == 0
    assert result.ungrounded == []
    assert result.invented_rate is None


def test_check_tool_selection_missing_extra_and_errors() -> None:
    item = _item({"x": _expected("brl", "1")}, tools=["a", "b"])
    trace = _trace(
        tool_calls=[_call("a"), _call("a", is_error=True), _call("c")],
    )
    result = check_tool_selection(item, trace)
    assert result.expected == ["a", "b"]
    assert result.called == ["a", "a", "c"]
    assert result.missing == ["b"]
    assert result.all_expected_called is False
    assert result.extra_calls == 1
    assert result.error_calls == 1


def test_check_tool_selection_never_negative_extra_calls() -> None:
    item = _item({}, tools=["a", "b"])
    result = check_tool_selection(item, _trace())
    assert result.missing == ["a", "b"]
    assert result.all_expected_called is False
    assert result.extra_calls == 0
    assert result.error_calls == 0
