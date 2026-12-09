"""Per-path ownership lookup across nested manifests (ENG-950)."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest
from typer.testing import CliRunner

from src.api import create_frontend, create_lib, create_service, create_system
from src.cli.main import app
from src.generator.inspection import ownership_lookup
from src.generator.inspection.ownership_lookup import GitIndexReader, lookup_ownership
from src.utils.errors import OwnershipLookupError

FENCED_TEXT = "orientation surface"
TEN_PATHS = (
    "AGENTS.md",
    "docs/architecture/README.md",
    "Makefile",
    "services/api/AGENTS.md",
    "services/api/src/main.py",
    "services/api/notes.txt",
    "apps/web/CLAUDE.md",
    "apps/web/.github/workflows/ci.yml",
    "libs/shared/docs/contracts/README.md",
    "libs/shared/.kickstart/scaffold.json",
)


@pytest.fixture
def system(tmp_path: Path) -> Path:
    """A system root with three child projects, each with its own manifest."""
    create_system("demo-sys", False, {}, root=str(tmp_path), cloud="none")
    root = tmp_path / "demo-sys"
    create_service("api", "python", False, {}, root=str(root / "services"))
    create_frontend("web", False, {}, root=str(root / "apps"))
    create_lib("shared", "python", False, {}, root=str(root / "libs"))
    return root.resolve()


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def edit_fence(path: Path) -> None:
    text = path.read_text()
    assert FENCED_TEXT in text
    path.write_text(text.replace(FENCED_TEXT, "hand-edited fence text", 1))


def git(root: Path, *args: str, stdin: str = "") -> str:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    identity = ("-c", "user.name=kickstart-test", "-c", "user.email=test@example.invalid")
    completed = subprocess.run(
        ["git", *identity, *args], cwd=root, env=env, input=stdin, check=True, capture_output=True, text=True
    )
    return completed.stdout.strip()


@pytest.mark.parametrize(
    "path,manifest_root,target,classification,status",
    [
        ("AGENTS.md", "", "AGENTS.md", "managed-region", "in-sync"),
        ("services/api/AGENTS.md", "services/api", "AGENTS.md", "managed-region", "in-sync"),
        ("libs/shared/Makefile", "libs/shared", "Makefile", "structural", "in-sync"),
        ("services/api/src/main.py", "services/api", "src/main.py", "seed", "not-checked"),
        ("services/api/notes.txt", "services/api", "notes.txt", "unmanaged", "unmanaged"),
        ("services", "", "services", "unmanaged", "unmanaged"),
    ],
)
def test_each_path_is_answered_by_its_nearest_manifest(
    system: Path, path: str, manifest_root: str, target: str, classification: str, status: str
) -> None:
    (answer,) = lookup_ownership([path], system).paths
    assert answer.path == path
    assert answer.manifest == system / manifest_root / ".kickstart/scaffold.json"
    assert (answer.target, answer.classification, answer.status) == (target, classification, status)


def test_path_outside_every_manifest_is_unmanaged_without_a_manifest(system: Path) -> None:
    (answer,) = lookup_ownership(["../elsewhere.txt"], system).paths
    assert (answer.manifest, answer.target, answer.classification, answer.status) == (
        None,
        None,
        "unmanaged",
        "unmanaged",
    )


def test_paths_resolve_relative_to_the_working_directory(system: Path) -> None:
    (answer,) = lookup_ownership(["../../AGENTS.md"], system / "services/api").paths
    assert answer.manifest == system / ".kickstart/scaffold.json" and answer.target == "AGENTS.md"


def test_current_and_parent_directory_arguments_are_unmanaged_directories(system: Path) -> None:
    here, parent = lookup_ownership([".", ".."], system / "services/api").paths
    assert (here.target, here.status) == ("services/api", "unmanaged")
    assert (parent.target, parent.status) == ("services", "unmanaged")


def test_ten_paths_inspect_each_manifest_once_within_a_second_without_writes(
    system: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inspected: list[Path] = []
    inspect = ownership_lookup.inspect_ownership

    def counting(root: Path, reader: ownership_lookup.ContentReader) -> ownership_lookup.OwnershipReport:
        inspected.append(root)
        return inspect(root, reader)

    monkeypatch.setattr(ownership_lookup, "inspect_ownership", counting)
    before = snapshot(system)
    started = time.perf_counter()
    lookup = lookup_ownership(TEN_PATHS, system)
    elapsed = time.perf_counter() - started
    assert elapsed < 1.0
    assert sorted(inspected) == sorted({system, system / "services/api", system / "apps/web", system / "libs/shared"})
    assert lookup.in_sync and len(lookup.paths) == len(TEN_PATHS)
    assert snapshot(system) == before


def test_edit_inside_a_fence_drifts_and_edit_outside_does_not(system: Path) -> None:
    agents = system / "services/api/AGENTS.md"
    agents.write_text(agents.read_text() + "\nProject-owned note outside the fence.\n")
    (outside,) = lookup_ownership(["services/api/AGENTS.md"], system).paths
    assert outside.status == "in-sync"
    edit_fence(agents)
    lookup = lookup_ownership(["services/api/AGENTS.md", "AGENTS.md"], system)
    drifted, root_agents = lookup.paths
    assert not lookup.in_sync
    assert (drifted.status, drifted.ownership_status) == ("drifted", "content-drift")
    assert "hand-edited fence text" in drifted.diff and "Project-owned note" not in drifted.diff
    assert root_agents.status == "in-sync"


def test_missing_recorded_path_drifts_and_missing_unrecorded_path_is_unmanaged(system: Path) -> None:
    (system / "apps/web/AGENTS.md").unlink()
    recorded, unrecorded = lookup_ownership(["apps/web/AGENTS.md", "apps/web/never-existed.md"], system).paths
    assert (recorded.status, recorded.ownership_status) == ("drifted", "would-create")
    assert unrecorded.status == "unmanaged"


def test_manifest_without_an_ownership_index_classifies_nothing(system: Path) -> None:
    manifest = system / "libs/shared/.kickstart/scaffold.json"
    payload = json.loads(manifest.read_text())
    del payload["ownership"]
    manifest.write_text(json.dumps(payload))
    edit_fence(system / "libs/shared/AGENTS.md")
    (answer,) = lookup_ownership(["libs/shared/AGENTS.md"], system).paths
    assert (answer.classification, answer.status) == ("unmanaged", "unmanaged")
    assert answer.manifest == manifest and "no ownership index" in answer.detail


def test_no_paths_or_an_invalid_enclosing_manifest_cannot_be_answered(system: Path) -> None:
    with pytest.raises(OwnershipLookupError, match="at least one path"):
        lookup_ownership([], system)
    (system / "apps/web/.kickstart/scaffold.json").write_text("{not json")
    with pytest.raises(OwnershipLookupError, match="apps/web"):
        lookup_ownership(["AGENTS.md", "apps/web/src/main.tsx"], system)


def test_cli_exit_codes_distinguish_clean_drifted_and_usage_errors(
    system: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(system)
    runner = CliRunner()
    clean = runner.invoke(app, ["ownership", *TEN_PATHS])
    assert clean.exit_code == 0, clean.output
    assert "not-checked" in clean.output and "unmanaged" in clean.output
    assert runner.invoke(app, ["ownership"]).exit_code == 2
    edit_fence(system / "AGENTS.md")
    drifted = runner.invoke(app, ["ownership", "AGENTS.md", "services/api/src/main.py"])
    assert drifted.exit_code == 1 and "drifted" in drifted.output and "hand-edited fence text" in drifted.output
    (system / ".kickstart/scaffold.json").write_text("[]")
    invalid = runner.invoke(app, ["ownership", "services/api/AGENTS.md", "README.md"])
    assert invalid.exit_code == 2 and "cannot answer" in invalid.output


def test_cli_json_reports_each_path_with_its_owning_manifest(system: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(system)
    result = CliRunner().invoke(app, ["ownership", "--json", "services/api/AGENTS.md", "README.md", "../x"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["staged"] is False and payload["in_sync"] is True
    agents, readme, outside = payload["paths"]
    assert set(agents) == {
        "path",
        "manifest",
        "target",
        "classification",
        "status",
        "check",
        "ownership_status",
        "detail",
        "diff",
    }
    assert agents["manifest"] == str(system / "services/api/.kickstart/scaffold.json")
    assert (agents["target"], agents["check"], agents["ownership_status"]) == ("AGENTS.md", "fenced-content", "in-sync")
    assert (readme["classification"], readme["status"]) == ("seed", "not-checked")
    assert outside["manifest"] is None and outside["status"] == "unmanaged"


def test_staged_judges_the_index_not_the_working_tree(system: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    git(system, "init", "-q")
    git(system, "add", "-A")
    git(system, "commit", "-q", "-m", "init")
    agents = system / "services/api/AGENTS.md"
    committed = agents.read_text()

    edit_fence(agents)
    assert lookup_ownership(["services/api/AGENTS.md"], system).paths[0].status == "drifted"
    assert lookup_ownership(["services/api/AGENTS.md"], system, staged=True).paths[0].status == "in-sync"

    git(system, "add", "services/api/AGENTS.md")
    agents.write_text(committed)
    assert lookup_ownership(["services/api/AGENTS.md"], system).paths[0].status == "in-sync"
    staged = lookup_ownership(["api/AGENTS.md"], system / "services", staged=True)
    assert staged.staged and staged.paths[0].status == "drifted"

    monkeypatch.chdir(system)
    result = CliRunner().invoke(app, ["ownership", "--staged", "--json", "services/api/AGENTS.md"])
    assert result.exit_code == 1 and json.loads(result.output)["staged"] is True


def test_staged_manifests_come_from_the_index(system: Path) -> None:
    git(system, "init", "-q")
    git(system, "add", "AGENTS.md", ".kickstart/scaffold.json")
    (answer,) = lookup_ownership(["services/api/AGENTS.md"], system, staged=True).paths
    assert answer.manifest == system / ".kickstart/scaffold.json"
    assert (answer.target, answer.status) == ("services/api/AGENTS.md", "unmanaged")


def test_staged_symlink_at_a_managed_path_is_not_followed(system: Path) -> None:
    git(system, "init", "-q")
    agents = system / "services/api/AGENTS.md"
    agents.unlink()
    agents.symlink_to("README.md")
    git(system, "add", "-A")
    (answer,) = lookup_ownership(["services/api/AGENTS.md"], system, staged=True).paths
    assert (answer.status, answer.ownership_status) == ("drifted", "unreadable")
    assert "symbolic link" in answer.detail


def test_staged_reader_refuses_entries_it_cannot_read_as_text(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    unstored = git(tmp_path, "hash-object", "--stdin", stdin="never written to the object store\n")
    git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{unstored},vendor/lib")
    git(tmp_path, "update-index", "--add", "--cacheinfo", f"100644,{unstored},ghost.txt")
    root = tmp_path.resolve()
    with GitIndexReader.open(root) as reader:
        assert not reader.is_file(root / "vendor/lib") and reader.is_file(root / "ghost.txt")
        assert not reader.is_file(root.parent / "outside.txt")
        with pytest.raises(FileNotFoundError):
            reader.read_text(root / "absent.txt")
        with pytest.raises(OSError, match="not a regular file"):
            reader.read_text(root / "vendor/lib")
        with pytest.raises(OSError, match="cannot read staged blob"):
            reader.read_text(root / "ghost.txt")


def test_staged_outside_a_git_work_tree_is_a_usage_error(system: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(system.parent))
    with pytest.raises(OwnershipLookupError, match="git work tree"):
        lookup_ownership(["AGENTS.md"], system, staged=True)


def test_command_module_import_skips_generation_and_network_modules() -> None:
    heavy = "{'requests', 'jinja2', 'src.generator.base'}"
    probe = f"import sys, src.cli.ownership; print(sorted({heavy} & set(sys.modules)))"
    repo = Path(__file__).resolve().parents[4]
    result = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=repo,
        env={**os.environ, "PYTHONPATH": str(repo)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"
