"""`kickstart amend` actions and exit codes (ENG-944)."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from src.cli.main import app
from src.generator.service import ServiceGenerator

runner = CliRunner()
ARCHITECTURE = "docs/architecture/README.md"


def generated(tmp_path: Path) -> Path:
    ServiceGenerator("api", "python", False, {}, root=str(tmp_path), auth="jwt").create()
    return tmp_path / "api"


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def amend(*args: str):
    return runner.invoke(app, ["amend", *args])


def test_plan_then_apply_then_repeat_reports_each_action(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    root = generated(tmp_path)
    before = tree(root)
    planned = amend(str(root), "--unset", "extensions.auth", "--json")
    assert planned.exit_code == 0, planned.output
    plan = json.loads(planned.output)
    assert (plan["action"], plan["ready"]) == ("planned", True)
    assert tree(root) == before

    applied = amend(
        str(root), "--unset", "extensions.auth", "--apply", "--expected-sha256", plan["source_sha256"], "--json"
    )
    assert applied.exit_code == 0, applied.output
    assert json.loads(applied.output)["action"] == "applied"
    assert {name for name in before if before[name] != tree(root)[name]} == {".kickstart/scaffold.json", ARCHITECTURE}

    for flags, action in ((["--json"], "already-current"), (["--apply", "--json"], "unchanged")):
        repeated = amend(str(root), "--unset", "extensions.auth", *flags)
        assert repeated.exit_code == 0, repeated.output
        assert json.loads(repeated.output)["action"] == action
    assert runner.invoke(app, ["plan", str(root)]).exit_code == 0
    assert runner.invoke(app, ["drift", str(root)]).exit_code == 0


def test_human_report_shows_the_diff_and_next_step(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    root = generated(tmp_path)
    planned = amend(str(root), "--unset", "extensions.auth")
    assert planned.exit_code == 0, planned.output
    text = " ".join(planned.output.split())
    assert ": planned" in text and "extensions.auth: jwt -> (unset)" in text
    assert f"rerender {ARCHITECTURE}" in text
    assert "--- current/.kickstart/scaffold.json" in planned.output
    assert "Ready; pass --apply" in text
    applied = amend(str(root), "--unset", "extensions.auth", "--apply")
    assert applied.exit_code == 0 and ": applied" in applied.output
    assert f"Wrote {ARCHITECTURE}, .kickstart/scaffold.json." in " ".join(applied.output.split())
    repeated = " ".join(amend(str(root), "--unset", "extensions.auth").output.split())
    assert "already records that value; nothing to apply." in repeated


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ([], "exactly one of --set"),
        (["--set", "extensions.auth=jwt", "--unset", "extensions.auth"], "exactly one of --set"),
        (["--set", "extensions.auth"], "FACT=VALUE"),
        (["--set", "project.name=other"], "not an amendable fact"),
        (["--set", "extensions.auth=oauth"], "unsupported extensions.auth value"),
        (["--set", "execution.platforms=moon", "--apply"], "unsupported execution.platforms value"),
    ],
)
def test_invalid_requests_exit_2_without_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str], message: str
) -> None:
    monkeypatch.chdir(tmp_path)
    root = generated(tmp_path)
    before = tree(root)
    result = amend(str(root), *args)
    assert result.exit_code == 2, result.output
    assert message in " ".join(result.output.split())
    assert tree(root) == before


def test_blocked_plan_exits_1_even_with_apply(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    root = generated(tmp_path)
    readme = root / ARCHITECTURE
    readme.write_text("\n".join(line for line in readme.read_text().splitlines() if "kickstart:" not in line) + "\n")
    before = tree(root)
    for flags in ([], ["--apply"]):
        result = amend(str(root), "--unset", "extensions.auth", "--json", *flags)
        assert result.exit_code == 1, result.output
        report = json.loads(result.output)
        assert (report["action"], report["ready"]) == ("blocked", False)
        assert report["regions"][0]["status"] == "unfenced"
    human = amend(str(root), "--unset", "extensions.auth", "--apply")
    assert human.exit_code == 1 and "nothing was written" in " ".join(human.output.split())
    assert tree(root) == before


def test_apply_of_an_already_recorded_value_says_nothing_was_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    root = generated(tmp_path)
    before = tree(root)
    result = amend(str(root), "--set", "extensions.auth=jwt", "--apply")
    assert result.exit_code == 0, result.output
    assert "already records that value; nothing was written." in " ".join(result.output.split())
    assert tree(root) == before


def test_stale_reviewed_hash_exits_2_without_writing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    root = generated(tmp_path)
    before = tree(root)
    result = amend(str(root), "--unset", "extensions.auth", "--apply", "--expected-sha256", "0" * 64)
    assert result.exit_code == 2 and "reviewed SHA-256" in " ".join(result.output.split())
    assert tree(root) == before


def test_missing_target_and_legacy_manifest_exit_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    missing = amend(str(tmp_path / "missing"), "--unset", "extensions.auth")
    assert missing.exit_code == 2 and "not an existing directory" in " ".join(missing.output.split())
    root = generated(tmp_path)
    path = root / ".kickstart/scaffold.json"
    path.write_text(path.read_text().replace('"schema_version": "4.0"', '"schema_version": "3.2"'))
    legacy = amend(str(root), "--unset", "extensions.auth")
    assert legacy.exit_code == 2 and "kickstart migrate" in " ".join(legacy.output.split())


def test_help_lists_the_amendable_facts() -> None:
    result = runner.invoke(app, ["amend", "--help"], env={"COLUMNS": "200"})
    assert result.exit_code == 0
    text = " ".join(result.output.split())
    for fact in (
        "extensions.database",
        "extensions.cache",
        "extensions.auth",
        "execution.platforms",
        "artifacts.kubernetes",
        "provider.targets",
    ):
        assert fact in text
