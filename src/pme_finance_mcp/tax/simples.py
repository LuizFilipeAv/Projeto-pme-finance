"""Simples Nacional: Fator R, annex selection, effective rate and monthly tax.

Rules from Lei Complementar 123/2006, art. 18 (wording of LC 155/2016):
- RBT12 is the gross revenue of the 12 months before the assessment month (§1).
- Effective rate = (RBT12 x nominal rate - deduction) / RBT12 (§1-A).
- Fator R = payroll of the 12 previous months / RBT12; >= 28% taxes under Anexo III,
  otherwise Anexo V (§5-J, §5-M).

Educational simplifications: no split per tax, no state sub-limits, no fixed ISS. A company with
RBT12 = 0 is taxed at the first band's nominal rate.
"""

from __future__ import annotations

import json
from decimal import ROUND_HALF_EVEN, Decimal
from functools import cache
from importlib import resources
from typing import Literal

from pydantic import BaseModel, ConfigDict

from pme_finance_mcp.money import Cents

Annex = Literal["III", "V"]

_SIX_PLACES = Decimal("0.000001")


class Bracket(BaseModel):
    """One revenue band of an annex. Amounts in cents."""

    model_config = ConfigDict(frozen=True)

    up_to_cents: int
    nominal_rate: Decimal
    deduction_cents: int


class TaxTables(BaseModel):
    """Versioned Simples Nacional tables loaded from `tables_2026.json`."""

    model_config = ConfigDict(frozen=True)

    name: str
    source: str
    verified_on: str
    fator_r_threshold: Decimal
    max_rbt12_cents: int
    annexes: dict[Annex, tuple[Bracket, ...]]


class OutsideSimplesError(ValueError):
    """RBT12 above the Simples Nacional ceiling."""


@cache
def load_tables() -> TaxTables:
    """Load and validate the bundled tax tables (cached)."""
    raw = resources.files(__package__).joinpath("tables_2026.json").read_text(encoding="utf-8")
    return TaxTables.model_validate(json.loads(raw))


def bracket_for(rbt12_cents: int, annex: Annex) -> Bracket:
    """Return the band of `annex` that contains `rbt12_cents`."""
    if rbt12_cents < 0:
        raise ValueError("RBT12 cannot be negative")
    tables = load_tables()
    for bracket in tables.annexes[annex]:
        if rbt12_cents <= bracket.up_to_cents:
            return bracket
    raise OutsideSimplesError(
        f"RBT12 of {rbt12_cents} cents exceeds the Simples Nacional ceiling "
        f"of {tables.max_rbt12_cents} cents"
    )


def fator_r(payroll12_cents: int, rbt12_cents: int) -> Decimal | None:
    """Fator R rounded to 6 places, or None when there is no revenue in the window."""
    if rbt12_cents == 0:
        return None
    ratio = Decimal(payroll12_cents) / Decimal(rbt12_cents)
    return ratio.quantize(_SIX_PLACES, rounding=ROUND_HALF_EVEN)


def annex_for(payroll12_cents: int, rbt12_cents: int) -> Annex:
    """Annex III when payroll12 / RBT12 >= threshold, else Annex V (exact comparison)."""
    if rbt12_cents == 0:
        return "V"
    threshold = load_tables().fator_r_threshold
    return "III" if Decimal(payroll12_cents) >= threshold * rbt12_cents else "V"


def _effective_rate_exact(rbt12_cents: int, annex: Annex) -> Decimal:
    bracket = bracket_for(rbt12_cents, annex)
    if rbt12_cents == 0:
        return bracket.nominal_rate
    numerator = Decimal(rbt12_cents) * bracket.nominal_rate - bracket.deduction_cents
    return numerator / Decimal(rbt12_cents)


def effective_rate(rbt12_cents: int, annex: Annex) -> Decimal:
    """Effective rate (fraction) rounded to 6 places, for display."""
    return _effective_rate_exact(rbt12_cents, annex).quantize(_SIX_PLACES, rounding=ROUND_HALF_EVEN)


def monthly_tax(revenue_cents: int, rbt12_cents: int, annex: Annex) -> Cents:
    """Tax of a month: revenue x exact effective rate, rounded half-even once, at the cent."""
    if revenue_cents < 0:
        raise ValueError("monthly revenue cannot be negative")
    tax = Decimal(revenue_cents) * _effective_rate_exact(rbt12_cents, annex)
    return Cents(int(tax.quantize(Decimal(1), rounding=ROUND_HALF_EVEN)))
