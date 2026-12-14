"""Agreement metrics and label loading for the judge calibration."""

from decimal import Decimal
from pathlib import Path

import yaml

from evals.calibration import LABELS_PATH, HumanLabel, agreement, calibration_pairs, load_labels
from evals.golden import load_golden
from evals.harness import Trace
from evals.judge import JudgeResult, JudgeVerdict
from evals.score import ScoredTrace, score_trace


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


def test_shipped_template_has_ten_local_tools_entries() -> None:
    raw = yaml.safe_load(LABELS_PATH.read_text("utf-8"))
    assert len(raw) == 10
    assert {(e["model"], e["mode"], e["repeat"]) for e in raw} == {
        ("qwen3:4b-instruct", "tools", 0)
    }
    assert len({e["question_id"] for e in raw}) == 10
    assert len({load_golden_category(e["question_id"]) for e in raw}) >= 7
    assert all(e["human_score"] is None for e in raw)


def load_golden_category(question_id: str) -> str:
    return next(i.category for i in load_golden() if i.id == question_id)


def _scored(question_id: str, score: int | None, repeat: int = 0) -> ScoredTrace:
    item = next(i for i in load_golden() if i.id == question_id)
    trace = Trace(question_id=question_id, model="qwen3:4b", mode="tools", repeat=repeat)
    scored = score_trace(trace, item, set())
    if score is None:
        return scored
    verdict = JudgeVerdict(score=score, rationale="r", unsupported_claims=[])
    judge = JudgeResult(verdict=verdict, input_tokens=1, output_tokens=1, cost_usd="0")
    return scored.model_copy(update={"judge": judge})


def test_ten_labels_agreement_computed_by_hand() -> None:
    ids = [f"q{n:03d}" for n in (1, 7, 12, 18, 22, 26, 31, 35, 38, 41)]
    human = [5, 4, 3, 2, 5, 1, 4, 3, 5, 2]
    judge = [5, 5, 3, 4, 4, 1, 2, 3, 5, 3]
    # |diff| = 0 1 0 2 1 0 2 0 0 1 -> exact 5/10 = 50.00, within one 8/10 = 80.00, mean 7/10 = 0.70
    labels = [
        HumanLabel(question_id=q, model="qwen3:4b", mode="tools", repeat=0, human_score=h)
        for q, h in zip(ids, human, strict=True)
    ]
    scored = [_scored(q, j) for q, j in zip(ids, judge, strict=True)]
    result = agreement(calibration_pairs(labels, scored))
    assert (result.n, str(result.exact_pct), str(result.within_one_pct)) == (10, "50.00", "80.00")
    assert str(result.mean_abs_diff) == "0.70"


def test_pairs_ignore_null_labels_unjudged_traces_and_other_repeats() -> None:
    def label(q: str, score: int | None, repeat: int = 0) -> HumanLabel:
        return HumanLabel(
            question_id=q, model="qwen3:4b", mode="tools", repeat=repeat, human_score=score
        )

    scored = [_scored("q001", 4), _scored("q007", None), _scored("q012", 2, repeat=1)]
    labels = [label("q001", 5), label("q007", 3), label("q012", 2), label("q018", None)]
    assert calibration_pairs(labels, scored) == [(5, 4)]
