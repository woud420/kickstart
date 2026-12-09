"""`kickstart adopt` dry run and `--apply`: actions, exit codes and output."""

from collections.abc import Callable
from dataclasses import dataclass
import json
import os
from pathlib import Path

from click import unstyle
import pytest
from typer import rich_utils
from typer.testing import CliRunner

from src.cli.main import app
from src.generator.frontend import FrontendGenerator
from src.generator.lib import CLIGenerator, LibraryGenerator
from src.generator.monorepo import SystemGenerator
from src.generator.service import ServiceGenerator
from tests.unit.generator.changes.test_region_rerender import ARCHITECTURE, legacy_readme

runner = CliRunner()


@dataclass(frozen=True)
class Kind:
    slug: str
    create: Callable[[Path], None]


KINDS = [
    Kind("service", lambda root: ServiceGenerator("p", "python", False, {}, root=str(root), database="postgres").create()),
    Kind("ts-worker", lambda root: ServiceGenerator(
        "p", "typescript", False, {}, root=str(root), runtime="cloudflare-workers").create()),
    Kind("rust-worker", lambda root: ServiceGenerator(
        "p", "rust", False, {}, root=str(root), runtime="cloudflare-workers").create()),
    Kind("frontend", lambda root: FrontendGenerator("p", False, {}, root=str(root)).create()),
    Kind("library", lambda root: LibraryGenerator("p", "python", False, {}, root=str(root)).create()),
    Kind("cli", lambda root: CLIGenerator("p", "rust", False, {}, root=str(root)).create()),
    Kind("system", lambda root: SystemGenerator("p", False, {}, root=str(root), runtime="hybrid").create()),
]


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file() and not p.is_symlink()}


def adopt(*args: str):
    return runner.invoke(app, ["adopt", *args])


def text(result) -> str:
    return " ".join(result.output.split())


@pytest.mark.parametrize("kind", KINDS, ids=[kind.slug for kind in KINDS])
def test_a_fresh_project_has_nothing_to_rerender(kind: Kind, tmp_path: Path) -> None:
    kind.create(tmp_path)
    root = tmp_path / "p"
    before = tree(root)

    dry_run = adopt(str(root))
    assert dry_run.exit_code == 0, dry_run.output
    assert "Nothing to re-render; no file was written." in text(dry_run)
    applied = adopt(str(root), "--apply", "--json")
    assert applied.exit_code == 0, applied.output
    report = json.loads(applied.output)
    assert (report["mode"], report["complete"], report["writes"]) == ("apply", True, [])
    assert len(report["entries"]) == 10 and {entry["action"] for entry in report["entries"]} == {"current"}
    assert tree(root) == before


def service_with_legacy_readme(tmp_path: Path) -> Path:
    ServiceGenerator("api", "python", False, {}, root=str(tmp_path)).create()
    root = tmp_path / "api"
    readme = root / ARCHITECTURE
    readme.write_text(legacy_readme(readme.read_text()))
    return root


def test_dry_run_shows_the_diff_then_apply_writes_it_and_the_repo_is_clean(tmp_path: Path) -> None:
    root = service_with_legacy_readme(tmp_path)
    before = tree(root)

    dry_run = adopt(str(root))
    assert dry_run.exit_code == 0, dry_run.output
    assert ": dry run" in dry_run.output
    assert f"rerender {ARCHITECTURE} (moves the fenced Layout list below the fence, unchanged)" in text(dry_run)
    assert f"--- current/{ARCHITECTURE}" in dry_run.output and f"+++ standard/{ARCHITECTURE}" in dry_run.output
    assert f"Ready; pass --apply to write {ARCHITECTURE}." in text(dry_run)
    assert tree(root) == before

    applied = adopt(str(root), "--apply")
    assert applied.exit_code == 0, applied.output
    assert f"rerendered {ARCHITECTURE}" in text(applied) and f"Wrote {ARCHITECTURE}." in text(applied)
    assert {name for name, content in tree(root).items() if before[name] != content} == {ARCHITECTURE}
    for command in (["plan"], ["plan", "--ownership"], ["drift"], ["adopt", "--check"]):
        result = runner.invoke(app, [command[0], str(root), *command[1:]])
        assert result.exit_code == 0, result.output

    settled = tree(root)
    again = adopt(str(root), "--apply", "--json")
    assert again.exit_code == 0 and json.loads(again.output)["writes"] == []
    assert tree(root) == settled


def test_content_drift_detail_names_the_command(tmp_path: Path) -> None:
    root = service_with_legacy_readme(tmp_path)
    result = runner.invoke(app, ["drift", str(root)])
    assert result.exit_code == 1
    assert "`kickstart adopt --apply` re-renders it" in text(result)


def test_seed_unfenced_and_missing_docs_exit_1_in_both_modes_and_stay_untouched(tmp_path: Path) -> None:
    root = service_with_legacy_readme(tmp_path)
    manifest = root / ".kickstart/scaffold.json"
    payload = json.loads(manifest.read_text())
    payload["ownership"]["docs/decisions/README.md"] = "seed"
    manifest.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    seed, unfenced, missing = (root / "docs/decisions/README.md", root / "AGENTS.md", root / "docs/operations/README.md")
    seed.write_text(seed.read_text().replace("Record architecture", "Write down architecture"))
    unfenced.write_text("# Our own agent map\n")
    missing.unlink()
    untouched = {path: path.read_bytes() for path in (seed, unfenced)}

    for flags in ([], ["--apply"]):
        result = adopt(str(root), "--json", *flags)
        assert result.exit_code == 1, result.output
        report = json.loads(result.output)
        assert report["complete"] is False
        assert [set(entry) for entry in report["entries"]] == [{"artifact", "target", "action", "detail", "diff"}] * 10
        by_target = {entry["target"]: entry["action"] for entry in report["entries"]}
        assert (by_target["docs/decisions/README.md"], by_target["AGENTS.md"]) == ("not-managed", "unfenced")
        assert by_target["docs/operations/README.md"] == "missing"
        assert by_target[ARCHITECTURE] == ("rerendered" if flags else "rerender")
    assert {path: path.read_bytes() for path in (seed, unfenced)} == untouched
    assert not missing.exists()
    human = adopt(str(root))
    assert human.exit_code == 1
    assert "Left for the project: AGENTS.md, docs/operations/README.md." in text(human)


def test_check_and_apply_together_is_a_usage_error(tmp_path: Path) -> None:
    root = service_with_legacy_readme(tmp_path)
    before = tree(root)
    result = adopt(str(root), "--check", "--apply")
    assert result.exit_code == 2
    assert "not both" in result.output
    assert tree(root) == before


@pytest.mark.parametrize("flags", [[], ["--apply"]], ids=["dry-run", "apply"])
def test_a_repository_without_a_manifest_is_a_usage_error(tmp_path: Path, flags: list[str]) -> None:
    (tmp_path / "AGENTS.md").write_text("# Agent Map\n")
    result = adopt(str(tmp_path), *flags)
    assert result.exit_code == 2
    assert "needs a valid manifest" in text(result)
    assert tree(tmp_path) == {"AGENTS.md": b"# Agent Map\n"}


def test_a_failed_write_exits_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = service_with_legacy_readme(tmp_path)
    before = tree(root)

    def deny(source: str, target: Path) -> None:
        raise PermissionError("test denied")

    monkeypatch.setattr(os, "replace", deny)
    result = adopt(str(root), "--apply")
    assert result.exit_code == 2
    assert "cannot re-render managed regions" in text(result) and "no file was changed" in text(result)
    assert tree(root) == before


@pytest.mark.parametrize("force_terminal", [False, True])
def test_help_describes_the_dry_run_apply_and_exit_codes(
    monkeypatch: pytest.MonkeyPatch, force_terminal: bool
) -> None:
    # CI forces a styled terminal, which splits an option name across colour codes.
    monkeypatch.setattr(rich_utils, "FORCE_TERMINAL", force_terminal)
    result = runner.invoke(app, ["adopt", "--help"], env={"COLUMNS": "200"})
    assert result.exit_code == 0
    plain = " ".join(unstyle(result.output).split())
    for phrase in (
        "--apply",
        "dry run",
        "The only files it creates are docs added to the standard",
        "1 = a managed doc is missing",
    ):
        assert phrase in plain
