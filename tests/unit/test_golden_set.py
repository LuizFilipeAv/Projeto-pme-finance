from collections import Counter

import duckdb

from evals.build_golden_set import build
from evals.golden import load_golden


def test_committed_golden_set_matches_the_analytics(demo_conn: duckdb.DuckDBPyConnection) -> None:
    """Expected values are generated, never typed (python -m evals.build_golden_set)."""
    assert load_golden() == build(demo_conn)


def test_golden_set_shape() -> None:
    items = load_golden()
    assert len(items) >= 40
    assert len({item.id for item in items}) == len(items)
    smoke = [item for item in items if item.smoke]
    assert sorted(Counter(item.category for item in smoke).values()) == [1] * 10
    for item in items:
        if item.category == "refusal":
            assert item.values == {}
            assert item.expected_tools == []
        else:
            assert item.values
            assert item.expected_tools
