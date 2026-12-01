from typer.testing import CliRunner

from pme_finance_mcp import __version__
from pme_finance_mcp.cli import app


def test_version_command_prints_package_version() -> None:
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == __version__
