from decimal import Decimal

from pme_finance_mcp.models import money, pct, pct_from_fraction


def test_money_carries_cents_and_brl() -> None:
    value = money(1_234_567)
    assert value.cents == 1_234_567
    assert value.brl == "R$ 12.345,67"
    assert value.model_dump(mode="json") == {"cents": 1_234_567, "brl": "R$ 12.345,67"}


def test_pct_rounds_half_even_and_handles_zero() -> None:
    assert pct(1, 3) == Decimal("33.33")
    assert pct(1, 8) == Decimal("12.50")
    assert pct(-50, 200) == Decimal("-25.00")
    assert pct(5, 0) is None


def test_pct_from_fraction() -> None:
    assert pct_from_fraction(Decimal("0.257349")) == Decimal("25.73")
    assert pct_from_fraction(Decimal("0.28")) == Decimal("28.00")
