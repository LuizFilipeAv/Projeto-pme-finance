"""Agreement between the human labels and the judge scores."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from evals.harness import Mode

LABELS_PATH = Path(__file__).parent / "human_labels.yaml"


class HumanLabel(BaseModel):
    question_id: str
    model: str
    mode: Mode
    repeat: int
    human_score: int | None = Field(default=None, ge=1, le=5)
    note: str = ""


class Agreement(BaseModel):
    n: int
    exact_pct: Decimal
    within_one_pct: Decimal
    mean_abs_diff: Decimal
    quadratic_weighted_kappa: Decimal | None


def load_labels(path: Path = LABELS_PATH) -> list[HumanLabel]:
    """Labels with a score; template entries with a null score are ignored."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    labels = [HumanLabel.model_validate(entry) for entry in raw]
    return [label for label in labels if label.human_score is not None]


def _q(value: Decimal, places: str) -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def agreement(pairs: list[tuple[int, int]]) -> Agreement:
    """Agreement of (human, judge) score pairs.

    Quadratic weighted kappa = 1 - observed / expected, where observed is the mean squared
    difference of the pairs and expected is the mean squared difference over all
    human x judge combinations (marginals taken independently). None when n < 2 or when
    expected is zero (both raters constant and equal).
    """
    n = len(pairs)
    if n == 0:
        return Agreement(
            n=0,
            exact_pct=Decimal("0.00"),
            within_one_pct=Decimal("0.00"),
            mean_abs_diff=Decimal("0.00"),
            quadratic_weighted_kappa=None,
        )
    diffs = [abs(h - j) for h, j in pairs]
    kappa: Decimal | None = None
    if n >= 2:
        observed = Decimal(sum(d * d for d in diffs)) / n
        expected = Decimal(sum((h - j) ** 2 for h, _ in pairs for _, j in pairs)) / (n * n)
        if expected != 0:
            kappa = _q(1 - observed / expected, "0.001")
    return Agreement(
        n=n,
        exact_pct=_q(Decimal(100 * sum(d == 0 for d in diffs)) / n, "0.01"),
        within_one_pct=_q(Decimal(100 * sum(d <= 1 for d in diffs)) / n, "0.01"),
        mean_abs_diff=_q(Decimal(sum(diffs)) / n, "0.01"),
        quadratic_weighted_kappa=kappa,
    )
