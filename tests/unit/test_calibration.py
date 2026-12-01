"""Agreement metrics and label loading for the judge calibration."""

from decimal import Decimal
from pathlib import Path

from evals.calibration import agreement, load_labels


def test_agreement_hand_computed() -> None:
    # pairs (human, judge): diffs 0, 1, 2 -> exact 1/3, within one 2/3, mean abs diff 3/3 = 1.00.
    # kappa: observed = (0 + 1 + 4) / 3 = 5/3.
    # expected = mean of (h - j)^2 over all 9 combinations, h in {5,4,2}, j in {5,3,4}:
    #   h=5: 0+4+1=5; h=4: 1+1+0=2; h=2: 9+1+4=14 -> 21/9 = 7/3.
    # kappa = 1 - (5/3) / (7/3) = 1 - 5/7 = 2/7 = 0.286.
    result = agreement([(5, 5), (4, 3), (2, 4)])
    assert result.n == 3
    assert result.exact_pct == Decimal("33.33")
    assert result.within_one_pct == Decimal("66.67")
    assert result.mean_abs_diff == Decimal("1.00")
    assert result.quadratic_weighted_kappa == Decimal("0.286")


def test_agreement_perfect_and_undefined_cases() -> None:
    perfect = agreement([(1, 1), (3, 3), (5, 5)])
    assert perfect.exact_pct == Decimal("100.00")
    assert perfect.quadratic_weighted_kappa == Decimal("1.000")
    assert agreement([(4, 4)]).quadratic_weighted_kappa is None
    assert agreement([(4, 4), (4, 4)]).quadratic_weighted_kappa is None
    assert agreement([]).n == 0


def test_load_labels_skips_null_scores(tmp_path: Path) -> None:
    path = tmp_path / "labels.yaml"
    path.write_text(
        "# comment\n"
        "- {question_id: q001, model: m, mode: tools, repeat: 0, human_score: 4, note: ok}\n"
        "- {question_id: q002, model: m, mode: tools, repeat: 0, human_score: null, note: ''}\n",
        encoding="utf-8",
    )
    labels = load_labels(path)
    assert [(label.question_id, label.human_score) for label in labels] == [("q001", 4)]
    assert load_labels() == []  # the shipped template has no scores yet
