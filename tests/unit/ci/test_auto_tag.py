import os
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[3] / ".github/workflows/auto-tag.yml"
STEPS = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["tag"]["steps"]


def test_release_credential_is_only_available_for_a_missing_tag(tmp_path: Path) -> None:
    checkout = next(step for step in STEPS if step.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["fetch-depth"] == 0
    assert checkout["with"]["persist-credentials"] is False
    assert "token" not in checkout["with"]

    push = next(step for step in STEPS if "git push" in step.get("run", ""))
    assert [step for step in STEPS if "secrets.RELEASE_TAG_TOKEN" in str(step)] == [push]
    assert push["if"] == "steps.version.outputs.exists == 'false'"
    validate = next(step for step in STEPS if "make release-check" in step.get("run", ""))
    assert validate["if"] == push["if"]
    assert STEPS.index(validate) < STEPS.index(push)

    result = subprocess.run(
        ["bash", "-e", "-c", push["run"]],
        cwd=tmp_path,
        env={"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GH_TOKEN": "", "TAG": "v1.2.3"},
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "::error::RELEASE_TAG_TOKEN" in result.stdout


@pytest.mark.parametrize(("existing", "expected"), [("v1.2.3", "true"), ("v1.2.30", "false")])
def test_auto_tag_uses_exact_fetched_tag_without_remote_access(tmp_path: Path, existing: str, expected: str) -> None:
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "1.2.3"\n', encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, env=env, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=ci@test.invalid", "commit", "--allow-empty", "-qm", "base"],
        cwd=tmp_path,
        env=env,
        check=True,
    )
    subprocess.run(["git", "tag", existing], cwd=tmp_path, env=env, check=True)
    output = tmp_path / "outputs"
    version = next(step for step in STEPS if step.get("id") == "version")
    subprocess.run(
        ["bash", "-e", "-c", version["run"]],
        cwd=tmp_path,
        env={**env, "GITHUB_OUTPUT": str(output)},
        check=True,
    )
    assert output.read_text(encoding="utf-8").splitlines() == ["tag=v1.2.3", f"exists={expected}"]


def test_new_release_tag_points_to_bump_and_is_not_moved(tmp_path: Path) -> None:
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    work.mkdir()
    gh = tmp_path / "gh"
    gh.write_text('#!/bin/sh\n[ "$*" = "auth setup-git --hostname github.com" ]\n', encoding="utf-8")
    gh.chmod(0o700)
    output = tmp_path / "outputs"
    env = {
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(tmp_path),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "file",
        "GITHUB_OUTPUT": str(output),
        "GH_TOKEN": "offline-test",
        "TAG": "v1.2.3",
    }

    def run(*args: str) -> str:
        return subprocess.run(args, cwd=work, env=env, text=True, capture_output=True, check=True).stdout.strip()

    run("git", "init", "-q", "--bare", str(origin))
    run("git", "init", "-q")
    run("git", "remote", "add", "origin", str(origin))
    (work / "pyproject.toml").write_text('[project]\nversion = "1.2.3"\n', encoding="utf-8")
    run("git", "add", "pyproject.toml")
    run("git", "-c", "user.name=Test", "-c", "user.email=ci@test.invalid", "commit", "-qm", "bump")
    bump = run("git", "rev-parse", "HEAD")
    version = next(step for step in STEPS if step.get("id") == "version")
    push = next(step for step in STEPS if "git push" in step.get("run", ""))
    run("bash", "-e", "-c", version["run"])
    assert output.read_text(encoding="utf-8").splitlines() == ["tag=v1.2.3", "exists=false"]
    run("bash", "-e", "-c", push["run"])
    assert run("git", "-C", str(origin), "cat-file", "-t", "v1.2.3") == "tag"

    run("git", "commit", "--allow-empty", "-qm", "later change")
    output.unlink()
    run("bash", "-e", "-c", version["run"])
    assert output.read_text(encoding="utf-8").splitlines() == ["tag=v1.2.3", "exists=true"]
    assert run("git", "-C", str(origin), "rev-parse", "v1.2.3^{}") == bump
