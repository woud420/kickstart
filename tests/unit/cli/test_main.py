"""Root command registration, version and completion behavior."""

import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from typer.testing import CliRunner


from src.cli.main import app


@patch("src.cli.main.__version__", "1.0.0")
def test_version_command(runner):
    """Test the version command displays the correct version."""
    result = runner.invoke(app, ["version"])

    assert result.exit_code == 0
    assert "kickstart v1.0.0" in result.stdout


def test_command_registration():
    """Test that all expected commands are registered."""
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0

    expected_commands = ["version", "upgrade", "completion", "create"]
    for expected_cmd in expected_commands:
        assert expected_cmd in result.stdout


def test_cli_import_defers_network_and_schema_libraries() -> None:
    probe = "import sys, src.cli.main; print(sorted({'requests', 'jsonschema'} & set(sys.modules)))"
    repo = Path(__file__).resolve().parents[3]
    result = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=repo,
        env={**os.environ, "PYTHONPATH": str(repo)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"
