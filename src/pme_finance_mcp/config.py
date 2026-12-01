"""Where the dataset lives and how the demo dataset is created."""

from __future__ import annotations

import os
from pathlib import Path

from pme_finance_mcp.data.generator import generate, write_dataset
from pme_finance_mcp.data.scenarios import build_ground_truth, validate, write_ground_truth

DATA_DIR_ENV = "PME_FINANCE_DATA_DIR"
DEMO_SEED = 42


def demo_data_dir() -> Path:
    """Per-user cache directory for the demo dataset."""
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "pme-finance-mcp" / f"demo-seed{DEMO_SEED}"


def ensure_demo_data(directory: Path | None = None) -> Path:
    """Generate the demo dataset (seed 42) unless it already exists; return its directory."""
    target = directory or demo_data_dir()
    if (target / "metadata.json").is_file():
        return target
    dataset = generate(seed=DEMO_SEED)
    truth = build_ground_truth(dataset)
    validate(dataset, truth)
    write_dataset(dataset, target)
    write_ground_truth(truth, target)
    return target


def resolve_data_dir(data_dir: Path | None, demo: bool) -> Path:
    """Explicit --data-dir wins, then $PME_FINANCE_DATA_DIR, then the demo dataset."""
    if data_dir is not None:
        return data_dir
    env = os.environ.get(DATA_DIR_ENV)
    if env:
        return Path(env)
    if demo:
        return ensure_demo_data()
    raise ValueError(f"no dataset: pass --data-dir, set ${DATA_DIR_ENV} or use --demo")
