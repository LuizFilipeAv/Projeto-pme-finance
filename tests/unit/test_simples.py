import itertools
from decimal import Decimal
from typing import get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pme_finance_mcp.tax.simples import (
    Annex,
    OutsideSimplesError,
    annex_for,
    bracket_for,
    effective_rate,
    fator_r,
    load_tables,
    monthly_tax,
)

RBT12_1_3M = 130_000_000  # R$ 1.300.000,00


def test_tables_have_six_ascending_bands_per_annex() -> None:
    tables = load_tables()
    for annex in get_args(Annex):
        limits = [b.up_to_cents for b in tables.annexes[annex]]
        assert len(limits) == 6
        assert limits == sorted(limits)
        assert limits[-1] == tables.max_rbt12_cents


@pytest.mark.parametrize("annex", get_args(Annex))
def test_effective_rate_is_continuous_at_every_band_boundary(annex: Annex) -> None:
    """The legal deductions make the effective rate continuous across bands 1-5, so a typo in
    the table breaks this. Band 6 is discontinuous in the law itself (ISS is collected apart
    above R$ 3.6M), so it is excluded."""
    bands = load_tables().annexes[annex][:5]
    for lower, upper in itertools.pairwise(bands):
        boundary = Decimal(lower.up_to_cents)
        rate_lower = (boundary * lower.nominal_rate - lower.deduction_cents) / boundary
        rate_upper = (boundary * upper.nominal_rate - upper.deduction_cents) / boundary
        assert rate_lower == rate_upper


@pytest.mark.parametrize(
    ("annex", "expected"),
    [
        ("V", Decimal("0.191846")),  # (1.3M x 20.5% - 17,100) / 1.3M = 249,400 / 1.3M
        ("III", Decimal("0.132585")),  # (1.3M x 16% - 35,640) / 1.3M = 172,360 / 1.3M
    ],
)
def test_effective_rate_band_4(annex: Annex, expected: Decimal) -> None:
    assert effective_rate(RBT12_1_3M, annex) == expected


@pytest.mark.parametrize(
    ("annex", "expected_cents"),
    [
        ("V", 1_918_462),  # 100,000.00 x 0.19184615384... = 19,184.615
        ("III", 1_325_846),  # 100,000.00 x 0.13258461538... = 13,258.46
    ],
)
def test_monthly_tax_uses_exact_rate_and_rounds_once(annex: Annex, expected_cents: int) -> None:
    assert monthly_tax(10_000_000, RBT12_1_3M, annex) == expected_cents


def test_first_band_uses_nominal_rate() -> None:
    assert effective_rate(15_000_000, "III") == Decimal("0.06")
    assert effective_rate(15_000_000, "V") == Decimal("0.155")
    assert monthly_tax(1_000_000, 15_000_000, "III") == 60_000


def test_zero_rbt12_uses_first_band_nominal_rate() -> None:
    assert effective_rate(0, "V") == Decimal("0.155")
    assert monthly_tax(1_000_000, 0, "III") == 60_000


def test_band_limits_are_inclusive() -> None:
    assert bracket_for(18_000_000, "III").nominal_rate == Decimal("0.06")
    assert bracket_for(18_000_001, "III").nominal_rate == Decimal("0.112")


def test_rbt12_above_ceiling_or_negative_is_rejected() -> None:
    with pytest.raises(OutsideSimplesError):
        bracket_for(480_000_001, "V")
    with pytest.raises(ValueError, match="negative"):
        bracket_for(-1, "V")
    with pytest.raises(ValueError, match="negative"):
        monthly_tax(-1, RBT12_1_3M, "V")


def test_annex_threshold_is_inclusive_at_28_percent() -> None:
    assert annex_for(2_800_000, 10_000_000) == "III"
    assert annex_for(2_799_999, 10_000_000) == "V"
    assert annex_for(5_000_000, 0) == "V"


def test_fator_r_value_and_no_revenue() -> None:
    assert fator_r(1, 3) == Decimal("0.333333")
    assert fator_r(2_800_000, 10_000_000) == Decimal("0.28")
    assert fator_r(100, 0) is None


@given(
    rbt12=st.integers(min_value=0, max_value=480_000_000),
    revenue=st.integers(min_value=0, max_value=50_000_000),
    annex=st.sampled_from(get_args(Annex)),
)
def test_effective_rate_between_zero_and_nominal(rbt12: int, revenue: int, annex: Annex) -> None:
    rate = effective_rate(rbt12, annex)
    assert Decimal(0) <= rate <= bracket_for(rbt12, annex).nominal_rate
    assert 0 <= monthly_tax(revenue, rbt12, annex) <= revenue
