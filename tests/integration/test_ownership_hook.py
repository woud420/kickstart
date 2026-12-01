"""The documented pre-commit recipe, run by git in a throwaway repository (ENG-950)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from tests.integration.conftest import REPO_ROOT, KickstartRunner

RECIPE_DOC = REPO_ROOT / "docs/operations/pre-commit-hook.md"
FENCED_TEXT = "orientation surface"


def documented_hook() -> str:
    match = re.search(r"```bash\n(#!/usr/bin/env bash\n.*?)```", RECIPE_DOC.read_text(encoding="utf-8"), re.DOTALL)
    assert match, f"{RECIPE_DOC} has no hook script"
    return match.group(1)


def test_documented_hook_passes_in_sync_and_outside_edits_and_blocks_fence_edits(
    kickstart_run: KickstartRunner, kickstart_env: dict[str, str], tmp_path: Path
) -> None:
    created = kickstart_run(
        "create", "service", "hooked", "--lang", "python", "--root", str(tmp_path), capture_output=True, text=True
    )
    assert created.returncode == 0, created.stdout + created.stderr
    repo = tmp_path / "hooked"

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    shim = bin_dir / "kickstart"
    # -P keeps the generated project's own src/ package off sys.path; kickstart comes from PYTHONPATH.
    shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" -P -m src.cli.main "$@"\n')
    shim.chmod(0o755)
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    (hooks / "pre-commit").write_text(documented_hook())
    (hooks / "pre-commit").chmod(0o755)

    env = {
        **kickstart_env,
        "PATH": f"{bin_dir}{os.pathsep}{kickstart_env['PATH']}",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "kickstart-test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "kickstart-test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
    }

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True, text=True)

    def commit(message: str) -> subprocess.CompletedProcess[str]:
        return git("commit", "-q", "-m", message)

    assert git("init", "-q").returncode == 0
    assert git("config", "core.hooksPath", str(hooks)).returncode == 0
    agents = repo / "AGENTS.md"

    git("add", "-A")
    initial = commit("in-sync managed files pass")
    assert initial.returncode == 0, initial.stdout + initial.stderr

    agents.write_text(agents.read_text() + "\nProject note outside the fence.\n")
    git("add", "AGENTS.md")
    outside = commit("edit outside the fence passes")
    assert outside.returncode == 0, outside.stdout + outside.stderr

    agents.write_text(agents.read_text().replace(FENCED_TEXT, "hand-edited fence text", 1))
    git("add", "AGENTS.md")
    blocked = commit("edit inside the fence is blocked")
    assert blocked.returncode == 1
    assert "drifted" in blocked.stderr and "AGENTS.md" in blocked.stderr
    assert "kickstart-managed region" in blocked.stderr

    # Partial staging: the index is clean, only the working tree carries the fence edit.
    git("reset", "-q", "AGENTS.md")
    readme = repo / "README.md"
    readme.write_text(readme.read_text() + "\nMore project prose.\n")
    git("add", "README.md")
    partial = commit("unstaged fence edit does not block")
    assert partial.returncode == 0, partial.stdout + partial.stderr

    git("checkout", "--", "AGENTS.md")
    git("rm", "-q", "AGENTS.md")
    deleted = commit("deleting a managed file is blocked")
    assert deleted.returncode == 1 and "would-create" in deleted.stderr

    log = git("log", "--format=%s")
    assert log.stdout.splitlines() == [
        "unstaged fence edit does not block",
        "edit outside the fence passes",
        "in-sync managed files pass",
    ]
