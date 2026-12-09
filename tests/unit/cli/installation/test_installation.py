"""Installation, read-only status and uninstallation behavior."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

from rich.console import Console

from src.cli.installation import commands as installation
from src.cli.main import app
from src.model.dto.telemetry import (
    CliInstallErrorCategory,
    CliInstallOutcome,
)
from src.utils import installer

_WIDE_ENV = {"SHELL": "/bin/zsh", "COLUMNS": "1000"}


class _FrozenPayloadSimulation:
    """Behave like a frozen kickstart whose payload was deleted, from `remove()` until the process exits.

    A real frozen build reads modules from its executable on demand, so after
    the payload is gone any new import or rich rendering (which imports lazily)
    ends the process with the bundle's runtime error instead of the command's.
    """

    def __init__(self, monkeypatch) -> None:
        self.gone = False
        self.exit_status: int | None = None
        original_print = Console.print

        def guarded_print(console, *args, **kwargs):
            if self.gone:
                raise SystemExit("ERROR: payload deleted; rich rendered after the removal")
            return original_print(console, *args, **kwargs)

        monkeypatch.setattr(Console, "print", guarded_print)
        monkeypatch.setattr(sys, "meta_path", [self, *sys.meta_path])
        monkeypatch.setattr(os, "_exit", self._exit)

    def find_spec(self, name, path=None, target=None):
        if self.gone:
            raise SystemExit(f"ERROR: payload deleted; imported {name} after the removal")
        return None

    def remove(self) -> None:
        self.gone = True

    def _exit(self, status: int):
        self.gone = False
        self.exit_status = status
        raise SystemExit(status)


def _managed_install(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    """Install a fake onedir payload; return (archive launcher, launcher dir, app root, rc file)."""
    archive = tmp_path / "archive" / "kickstart-test"
    (archive / "_internal").mkdir(parents=True)
    archive_launcher = archive / installer.BINARY_NAME
    archive_launcher.write_text("#!/bin/sh\n")
    archive_launcher.chmod(0o755)
    target_dir = tmp_path / "bin"
    app_root = tmp_path / "share" / "kickstart"
    installer.install_binary(archive_launcher, target_dir, app_root=app_root)
    rc_file = tmp_path / ".zshrc"
    rc_file.write_text("# existing\n")
    installer.update_path_in_rc(rc_file, installer.path_update_snippet("zsh", target_dir))
    return archive_launcher, target_dir, app_root, rc_file


def _uninstall_args(target_dir: Path, app_root: Path, rc_file: Path) -> list[str]:
    return [
        "uninstall",
        "--target",
        str(target_dir),
        "--app-dir",
        str(app_root),
        "--rc-file",
        str(rc_file),
        "--shell",
        "zsh",
        "--clean-path",
    ]


def test_install_from_nested_payload_refuses_and_points_at_upgrade(runner, tmp_path):
    """ENG-205 fallback: `install --force` from inside the app root must not delete itself."""
    app_root = tmp_path / "share" / "kickstart"
    nested = app_root / "current" / ".kickstart" / "current"
    (nested / "_internal").mkdir(parents=True)
    (app_root / "current" / "_internal").mkdir()
    running = nested / "kickstart"
    running.write_text("#!/bin/sh\n")
    running.chmod(0o755)

    with (
        patch("src.cli.installation.commands.current_binary_path", return_value=running),
        patch("src.cli.installation.commands.capture_cli_install_terminal") as capture,
    ):
        result = runner.invoke(
            app,
            ["install", "--target", str(tmp_path / "bin"), "--app-dir", str(app_root), "--force"],
        )

    assert result.exit_code == 1
    assert "Install failed" in result.stdout
    assert "kickstart upgrade" in result.stdout
    assert running.exists()
    assert capture.call_args.args[0] is CliInstallOutcome.FAILED
    assert capture.call_args.args[1] is CliInstallErrorCategory.EXPECTED_ERROR


def test_install_command_check_mode(runner, tmp_path, single_file_binary):
    """`install --check` reports status without modifying the filesystem."""
    source = single_file_binary
    target_dir = tmp_path / "user-bin"

    with (
        patch("src.cli.installation.commands.current_binary_path", return_value=source),
        patch("src.cli.installation.commands.capture_cli_install_terminal") as capture,
    ):
        result = runner.invoke(
            app,
            ["install", "--target", str(target_dir), "--check", "--shell", "zsh"],
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "SHELL": "/bin/zsh"},
        )

    assert result.exit_code == 0
    assert "Install status" in result.stdout
    assert "missing" in result.stdout
    assert not (target_dir / "kickstart").exists()
    capture.assert_not_called()


def test_install_command_copies_binary_and_prints_path_hint(runner, tmp_path, single_file_binary):
    """Without --update-path the installer copies the binary and prints PATH instructions."""
    source = single_file_binary
    target_dir = tmp_path / "user-bin"

    with (
        patch("src.cli.installation.commands.current_binary_path", return_value=source),
        patch("src.cli.installation.commands.capture_cli_install_terminal") as capture,
    ):
        result = runner.invoke(
            app,
            ["install", "--target", str(target_dir), "--shell", "zsh"],
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": str(tmp_path),
                "SHELL": "/bin/zsh",
                "COLUMNS": "400",
                "TERM": "dumb",
            },
        )

    assert result.exit_code == 0, result.stdout
    assert (target_dir / "kickstart").exists()
    assert f'export PATH="{target_dir}:$PATH"' in result.stdout
    assert "not on your PATH" in result.stdout
    capture.assert_called_once()
    assert capture.call_args.args[0].value == "success"
    assert capture.call_args.args[1].value == "none"
    assert capture.call_args.args[2].value == "single_file"


def test_install_command_updates_rc_file(runner, tmp_path, single_file_binary):
    """`install --update-path` writes a managed block into the rc file."""
    source = single_file_binary
    target_dir = tmp_path / "user-bin"
    rc_file = tmp_path / ".zshrc"
    rc_file.write_text("# existing\n")

    with patch("src.cli.installation.commands.current_binary_path", return_value=source):
        result = runner.invoke(
            app,
            [
                "install",
                "--target",
                str(target_dir),
                "--rc-file",
                str(rc_file),
                "--shell",
                "zsh",
                "--update-path",
            ],
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "SHELL": "/bin/zsh"},
        )

    assert result.exit_code == 0, result.stdout
    contents = rc_file.read_text()
    assert "# existing" in contents
    assert f'export PATH="{target_dir}:$PATH"' in contents


def test_install_command_skips_path_when_already_on_path(runner, tmp_path, single_file_binary):
    """When the install dir is already on PATH we never touch the rc file."""
    source = single_file_binary
    target_dir = tmp_path / "user-bin"
    rc_file = tmp_path / ".zshrc"

    with patch("src.cli.installation.commands.current_binary_path", return_value=source):
        result = runner.invoke(
            app,
            [
                "install",
                "--target",
                str(target_dir),
                "--rc-file",
                str(rc_file),
                "--shell",
                "zsh",
                "--update-path",
            ],
            env={"PATH": str(target_dir), "HOME": str(tmp_path), "SHELL": "/bin/zsh"},
        )

    assert result.exit_code == 0
    assert "already on your PATH" in result.stdout
    assert not rc_file.exists()


def test_install_command_refuses_overwrite_without_force(runner, tmp_path, single_file_binary):
    """Without --force the install command exits non-zero if the destination exists."""
    source = single_file_binary
    target_dir = tmp_path / "user-bin"
    target_dir.mkdir()
    (target_dir / "kickstart").write_text("placeholder")

    with (
        patch("src.cli.installation.commands.current_binary_path", return_value=source),
        patch("src.cli.installation.commands.capture_cli_install_terminal") as capture,
    ):
        result = runner.invoke(
            app,
            ["install", "--target", str(target_dir), "--shell", "zsh"],
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "SHELL": "/bin/zsh"},
        )

    assert result.exit_code != 0
    capture.assert_called_once()
    assert capture.call_args.args[0].value == "failed"
    assert capture.call_args.args[1].value == "destination_conflict"


def test_uninstall_command_removes_binary(runner, tmp_path):
    """The uninstall command removes the binary and optionally cleans the rc file."""
    target_dir = tmp_path / "user-bin"
    target_dir.mkdir()
    (target_dir / "kickstart").write_text("#!/bin/sh\n")
    rc_file = tmp_path / ".zshrc"
    rc_file.write_text(
        f'# existing\n# >>> kickstart install >>>\nexport PATH="{target_dir}:$PATH"\n# <<< kickstart install <<<\n'
    )

    result = runner.invoke(
        app,
        [
            "uninstall",
            "--target",
            str(target_dir),
            "--rc-file",
            str(rc_file),
            "--shell",
            "zsh",
            "--clean-path",
        ],
        env={"HOME": str(tmp_path), "SHELL": "/bin/zsh"},
    )

    assert result.exit_code == 0, result.stdout
    assert not (target_dir / "kickstart").exists()
    assert "# >>> kickstart install >>>" not in rc_file.read_text()


def test_uninstall_from_installed_copy_removes_payload_last_and_exits_cleanly(runner, tmp_path, monkeypatch):
    """ENG-952: the installed copy cleans the rc file first, deletes itself last, and exits 0."""
    _, target_dir, app_root, rc_file = _managed_install(tmp_path)
    launcher = target_dir / installer.BINARY_NAME
    monkeypatch.setattr(installer.sys, "argv", [str(launcher)])
    simulation = _FrozenPayloadSimulation(monkeypatch)
    rc_cleaned_before_removal: list[bool] = []

    def remove_running_payload(*args, **kwargs):
        rc_cleaned_before_removal.append(installer.MARKER_BEGIN not in rc_file.read_text())
        removed = installer.uninstall_binary(*args, **kwargs)
        simulation.remove()
        return removed

    monkeypatch.setattr(installation, "uninstall_binary", remove_running_payload)

    result = runner.invoke(app, _uninstall_args(target_dir, app_root, rc_file), env=_WIDE_ENV)

    assert result.exit_code == 0, result.output
    assert simulation.exit_status == 0
    assert result.stdout == f"✔ Removed managed PATH block from {rc_file}\n✔ Removed {launcher}\n"
    assert rc_cleaned_before_removal == [True]
    assert not launcher.exists() and not launcher.is_symlink()
    assert not app_root.exists()
    assert rc_file.read_text() == "# existing\n"


def test_uninstall_from_installed_copy_reports_a_partial_removal_failure(runner, tmp_path, monkeypatch):
    """A removal that fails after the payload is partly gone reports its own error and exits 1."""
    _, target_dir, app_root, rc_file = _managed_install(tmp_path)
    launcher = target_dir / installer.BINARY_NAME
    monkeypatch.setattr(installer.sys, "argv", [str(launcher)])
    simulation = _FrozenPayloadSimulation(monkeypatch)

    def fail_partway(*args, **kwargs):
        launcher.unlink()
        (app_root / installer.APP_DIR_NAME / installer.BINARY_NAME).unlink()
        simulation.remove()
        raise PermissionError(13, "Permission denied", str(app_root / installer.APP_DIR_NAME / "_internal"))

    monkeypatch.setattr(installation, "uninstall_binary", fail_partway)

    result = runner.invoke(app, _uninstall_args(target_dir, app_root, rc_file), env=_WIDE_ENV)

    assert result.exit_code == 1, result.output
    assert simulation.exit_status == 1
    assert result.stdout == (
        f"✔ Removed managed PATH block from {rc_file}\n"
        f"Uninstall failed: [Errno 13] Permission denied: '{app_root / installer.APP_DIR_NAME / '_internal'}'\n"
    )


def test_uninstall_from_extracted_archive_keeps_the_in_process_path(runner, tmp_path, monkeypatch):
    """An invocation outside the app root removes, prints and cleans in today's order without os._exit."""
    archive_launcher, target_dir, app_root, rc_file = _managed_install(tmp_path)
    launcher = target_dir / installer.BINARY_NAME
    monkeypatch.setattr(installer.sys, "argv", [str(archive_launcher)])

    def unexpected_exit(status: int):
        raise AssertionError(f"os._exit({status}) called outside a self-uninstall")

    monkeypatch.setattr(os, "_exit", unexpected_exit)

    result = runner.invoke(app, _uninstall_args(target_dir, app_root, rc_file), env=_WIDE_ENV)

    assert result.exit_code == 0, result.output
    assert result.stdout == f"✔ Removed {launcher}\n✔ Removed managed PATH block from {rc_file}\n"
    assert not launcher.exists() and not launcher.is_symlink()
    assert not app_root.exists()
    assert archive_launcher.exists()


def test_uninstall_command_when_nothing_installed(runner, tmp_path):
    """The uninstall command is graceful when the binary is not present."""
    result = runner.invoke(
        app,
        ["uninstall", "--target", str(tmp_path / "missing")],
        env={"HOME": str(tmp_path), "SHELL": "/bin/zsh"},
    )

    assert result.exit_code == 0
    assert "Nothing to uninstall" in result.stdout


def test_install_context_check_does_not_modify_filesystem(runner, tmp_path, single_file_binary):
    """--check must not create the target directory or the rc file."""
    source = single_file_binary
    target_dir = tmp_path / "untouched"
    rc_file = tmp_path / ".not-touched"

    with patch("src.cli.installation.commands.current_binary_path", return_value=source):
        result = runner.invoke(
            app,
            [
                "install",
                "--target",
                str(target_dir),
                "--rc-file",
                str(rc_file),
                "--shell",
                "zsh",
                "--check",
            ],
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "SHELL": "/bin/zsh", "COLUMNS": "400", "TERM": "dumb"},
        )

    assert result.exit_code == 0
    assert not target_dir.exists()
    assert not rc_file.exists()
    assert "Install status" in result.stdout


def test_install_update_path_without_resolvable_rc(runner, tmp_path, single_file_binary):
    """--update-path with an unknown shell prints manual instructions and exits 0."""
    source = single_file_binary
    target_dir = tmp_path / "user-bin"

    with patch("src.cli.installation.commands.current_binary_path", return_value=source):
        result = runner.invoke(
            app,
            [
                "install",
                "--target",
                str(target_dir),
                "--shell",
                "unknown-shell",
                "--update-path",
            ],
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "SHELL": "", "COLUMNS": "400", "TERM": "dumb"},
        )

    assert result.exit_code == 0
    assert (target_dir / "kickstart").exists()
    assert "Could not infer a shell rc file" in result.stdout


def test_uninstall_with_clean_path_no_block_present(runner, tmp_path):
    """uninstall --clean-path against an rc file with no managed block reports gracefully."""
    target_dir = tmp_path / "user-bin"
    target_dir.mkdir()
    (target_dir / "kickstart").write_text("#!/bin/sh\n")
    rc_file = tmp_path / ".zshrc"
    rc_file.write_text("# user content only\n")

    result = runner.invoke(
        app,
        [
            "uninstall",
            "--target",
            str(target_dir),
            "--rc-file",
            str(rc_file),
            "--shell",
            "zsh",
            "--clean-path",
        ],
        env={"HOME": str(tmp_path), "SHELL": "/bin/zsh", "COLUMNS": "400", "TERM": "dumb"},
    )

    assert result.exit_code == 0
    assert "No managed PATH block" in result.stdout
    assert rc_file.read_text() == "# user content only\n"
