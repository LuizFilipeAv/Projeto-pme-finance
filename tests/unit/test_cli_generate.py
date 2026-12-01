import hashlib
from pathlib import Path

from typer.testing import CliRunner

from pme_finance_mcp.cli import app


def _digest(directory: Path) -> str:
    sha = hashlib.sha256()
    for path in sorted(directory.iterdir()):
        sha.update(path.name.encode())
        sha.update(path.read_bytes())
    return sha.hexdigest()


def test_generate_is_byte_for_byte_deterministic(tmp_path: Path) -> None:
    runner = CliRunner()
    first, second = tmp_path / "a", tmp_path / "b"
    for out in (first, second):
        result = runner.invoke(app, ["generate", "--seed", "42", "--out", str(out)])
        assert result.exit_code == 0, result.output
        assert "7 planted scenarios" in result.stdout
    assert _digest(first) == _digest(second)
    assert sorted(p.name for p in first.iterdir()) == [
        "bank_balance.csv",
        "clients.csv",
        "contracts.csv",
        "expenses.csv",
        "ground_truth.json",
        "invoices.csv",
        "metadata.json",
        "payroll.csv",
        "prior_history.csv",
    ]


def test_short_period_skips_out_of_range_scenarios(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["generate", "--months", "6", "--out", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "planted scenarios" in result.stdout
