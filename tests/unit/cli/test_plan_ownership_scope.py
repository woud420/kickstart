"""`kickstart plan` compares the docs `kickstart adopt` would write and calls the rest not-managed."""

import json
from pathlib import Path
import shutil

import pytest
from typer.testing import CliRunner

from src.cli.main import app
from src.generator.service import ServiceGenerator

runner = CliRunner()

MANIFEST = ".kickstart/scaffold.json"
AGENTS = "AGENTS.md"
DOCS_INDEX = "docs/README.md"
IDEAS = "docs/ideas/README.md"
OPERATIONS = "docs/operations/README.md"
NOT_COMPARED = "ownership records this file as a seed or does not record it; not compared"
ALL_COMMANDS = [("adopt", "--check"), ("plan",), ("plan", "--ownership"), ("drift",), ("adopt",)]


def service(tmp_path: Path) -> Path:
    ServiceGenerator("api", "python", False, {}, root=str(tmp_path)).create()
    return tmp_path / "api"


def reword(path: Path) -> None:
    """Change one line inside the doc's fence, as a release that rewords the standard does."""
    text = path.read_text()
    assert text.count("orientation surface") == 1, path
    path.write_text(text.replace("orientation surface", "starting point"))


def edit_ownership(root: Path, change: str, target: str = AGENTS) -> None:
    payload = json.loads((root / MANIFEST).read_text())
    if change == "empty":
        payload["ownership"] = {}
    elif change == "seed":
        payload["ownership"][target] = "seed"
    elif change == "unlisted":
        del payload["ownership"][target]
    elif change == "none":
        del payload["ownership"]
    (root / MANIFEST).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def run(*args: str) -> tuple[int, dict]:
    result = runner.invoke(app, [*args, "--json"])
    return result.exit_code, json.loads(result.output)


def exit_codes(root: Path) -> dict[str, int]:
    return {" ".join(command): run(command[0], str(root), *command[1:])[0] for command in ALL_COMMANDS}


def not_managed(report: dict, key: str) -> set[str]:
    return {entry["target"] for entry in report["entries"] if entry[key] == "not-managed"}


@pytest.mark.parametrize("change", ["empty", "seed", "unlisted"])
def test_plan_and_adopt_agree_on_a_reworded_doc_the_map_does_not_manage(tmp_path: Path, change: str) -> None:
    root = service(tmp_path)
    reword(root / AGENTS)
    edit_ownership(root, change)
    reworded = (root / AGENTS).read_bytes()

    code, applied = run("adopt", str(root), "--apply")
    assert (code, applied["writes"]) == (0, [])
    assert (root / AGENTS).read_bytes() == reworded

    code, plan = run("plan", str(root))
    assert (code, plan["in_sync"]) == (0, True)
    entry = next(entry for entry in plan["entries"] if entry["target"] == AGENTS)
    assert (entry["status"], entry["detail"], entry["diff"]) == ("not-managed", NOT_COMPARED, "")
    assert not_managed(plan, "status") == not_managed(applied, "action")
    assert set(exit_codes(root).values()) == {0}


def test_an_empty_map_compares_nothing_and_a_recorded_map_still_reports_drift(tmp_path: Path) -> None:
    root = service(tmp_path)
    reword(root / AGENTS)

    code, plan = run("plan", str(root))
    assert code == 1
    assert {entry["target"]: entry["status"] for entry in plan["entries"] if entry["status"] != "in-sync"} == {
        AGENTS: "content-drift"
    }

    edit_ownership(root, "empty")
    code, plan = run("plan", str(root))
    assert (code, {entry["status"] for entry in plan["entries"]}) == (0, {"not-managed"})


def test_human_output_never_calls_an_unmanaged_region_owned(tmp_path: Path) -> None:
    root = service(tmp_path)
    reword(root / AGENTS)
    edit_ownership(root, "seed")

    result = runner.invoke(app, ["plan", str(root)])
    output = " ".join(result.output.split())
    assert result.exit_code == 0, result.output
    assert f"not-managed {AGENTS} ({NOT_COMPARED})" in output
    assert "owned region" not in output and "content-drift" not in output


def test_a_seed_path_with_nothing_at_it_is_not_reported_as_would_create(tmp_path: Path) -> None:
    root = service(tmp_path)
    edit_ownership(root, "seed", OPERATIONS)
    (root / OPERATIONS).unlink()

    code, plan = run("plan", str(root))
    code_adopt, dry_run = run("adopt", str(root))
    assert (code, code_adopt) == (0, 0)
    assert not_managed(plan, "status") == not_managed(dry_run, "action") == {OPERATIONS}


def test_without_ownership_records_an_added_doc_is_compared_only_while_kickstart_fenced_it(tmp_path: Path) -> None:
    root = service(tmp_path)
    edit_ownership(root, "none")
    index = root / DOCS_INDEX

    def docs_index() -> tuple[int, str, str]:
        code, plan = run("plan", str(root))
        dry_run = run("adopt", str(root))[1]
        action = next(entry["action"] for entry in dry_run["entries"] if entry["target"] == DOCS_INDEX)
        return code, next(entry["status"] for entry in plan["entries"] if entry["target"] == DOCS_INDEX), action

    assert docs_index() == (0, "in-sync", "current")

    fenced = index.read_text()
    assert fenced.count("Durable project documentation") == 1
    index.write_text(fenced.replace("Durable project documentation", "Project documentation"))
    assert docs_index() == (1, "content-drift", "rerender")

    index.write_text("# Our own documentation\n")
    assert docs_index() == (0, "not-managed", "not-managed")

    index.write_text("# Our docs\n<!-- kickstart:begin docs-index -->\n")
    assert docs_index() == (0, "not-managed", "not-managed")

    index.unlink()
    assert docs_index() == (1, "would-create", "create")


@pytest.mark.parametrize("recorded", [True, False])
@pytest.mark.parametrize("kind", ["file", "directory", "symlink", "dangling-symlink"])
def test_anything_at_an_unlisted_added_docs_path_is_the_projects_own(tmp_path: Path, kind: str, recorded: bool) -> None:
    root = service(tmp_path)
    edit_ownership(root, "unlisted" if recorded else "none", DOCS_INDEX)
    path, elsewhere = root / DOCS_INDEX, tmp_path / "elsewhere.md"
    path.unlink()
    if kind == "file":
        path.write_text("# Our own docs\n")
    elif kind == "directory":
        path.mkdir()
    else:
        if kind == "symlink":
            elsewhere.write_text("# Shared docs\n")
        path.symlink_to(elsewhere)

    code, plan = run("plan", str(root))
    code_adopt, dry_run = run("adopt", str(root))
    assert (code, code_adopt) == (0, 0)
    assert not_managed(plan, "status") == not_managed(dry_run, "action") == {DOCS_INDEX}


def test_an_added_doc_behind_a_symlinked_directory_is_a_finding_for_both_commands(tmp_path: Path) -> None:
    root = service(tmp_path)
    edit_ownership(root, "unlisted", IDEAS)
    shutil.rmtree(root / "docs/ideas")
    (tmp_path / "outside").mkdir()
    (root / "docs/ideas").symlink_to(tmp_path / "outside", target_is_directory=True)

    code, plan = run("plan", str(root))
    code_adopt, dry_run = run("adopt", str(root))
    assert (code, code_adopt) == (1, 1)
    assert next(entry["status"] for entry in plan["entries"] if entry["target"] == IDEAS) == "unreadable"
    assert next(entry["action"] for entry in dry_run["entries"] if entry["target"] == IDEAS) == "blocked"
    assert not list((tmp_path / "outside").iterdir())
