import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import duckdb
import pytest
from hypothesis import settings

from pme_finance_mcp.data.generator import generate, write_dataset
from pme_finance_mcp.data.loader import connect
from pme_finance_mcp.data.scenarios import build_ground_truth, write_ground_truth

# Property tests query DuckDB; wall-clock deadlines flake on busy machines and CI runners.
settings.register_profile("default", deadline=None)
settings.load_profile("default")


@pytest.fixture(scope="session")
def demo_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The default demo dataset (seed 42, 24 months) written once per test session."""
    out = tmp_path_factory.mktemp("demo")
    dataset = generate(seed=42)
    write_dataset(dataset, out)
    write_ground_truth(build_ground_truth(dataset), out)
    return out


@pytest.fixture(scope="session")
def demo_truth(demo_dir: Path) -> dict[str, Any]:
    truth: dict[str, Any] = json.loads((demo_dir / "ground_truth.json").read_text("utf-8"))
    return truth


@pytest.fixture
def demo_conn(demo_dir: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    conn = connect(demo_dir)
    yield conn
    conn.close()
