"""A repository generated before the docs index and `docs/ideas/` joined the standard, after upgrading kickstart."""

import json
from pathlib import Path
import shutil

import pytest
from typer.testing import CliRunner

from src.cli.main import app
from src.generator.service import ServiceGenerator

runner = CliRunner()

MANIFEST = ".kickstart/scaffold.json"
DOCS_INDEX = "docs/README.md"
IDEAS = "docs/ideas/README.md"
CHANGED = ["AGENTS.md", "docs/decisions/README.md", "docs/architecture/README.md"]


def swap(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert text.count(old) == 1, (path, old)
    path.write_text(text.replace(old, new))


def pre_change_repo(tmp_path: Path, *, ownership: bool = True) -> Path:
    ServiceGenerator("api", "python", False, {}, root=str(tmp_path)).create()
    root = tmp_path / "api"
    (root / DOCS_INDEX).unlink()
    shutil.rmtree(root / "docs/ideas")
    payload = json.loads((root / MANIFEST).read_text())
    del payload["ownership"][DOCS_INDEX], payload["ownership"][IDEAS]
    if not ownership:
        del payload["ownership"]
    (root / MANIFEST).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    swap(
        root / "AGENTS.md",
        "- Use `docs/ideas/` for proposals, experiments, and future directions.\n"
        "- Read `docs/README.md` for category definitions and file naming rules.\n",
        "",
    )
    swap(
        root / "docs/decisions/README.md",
        "Proposals, experiments, and future directions live in `docs/ideas/`; when one is resolved, "
        "move it here with `git mv` and rewrite it as the outcome. Research artifacts land here as "
        "`*-research.md` files feeding a decision.\n",
        "Keep speculative ideas in your tracker until they earn research; research "
        "artifacts land here as `*-research.md` files feeding a decision.\n",
    )
    architecture = root / "docs/architecture/README.md"
    swap(architecture, " and proposals in `docs/ideas/`.\n", ".\n")
    swap(architecture, "- `docs/ideas/` — proposals, experiments, and future directions\n", "")
    return root


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file() and not p.is_symlink()}


def run(*args: str) -> tuple[int, dict]:
    result = runner.invoke(app, [*args, "--json"])
    return result.exit_code, json.loads(result.output)


def adopt_check(root: Path) -> tuple[int, list[str], dict[str, str]]:
    code, report = run("adopt", str(root), "--check")
    gaps = [artifact["path"] for artifact in report["artifacts"] if artifact["issue"] or not artifact["present"]]
    findings = {entry["target"]: entry["status"] for entry in report["drift"]["entries"] if entry["status"] != "in-sync"}
    return code, gaps, findings


def statuses(report: dict, key: str = "status") -> dict[str, str]:
    return {entry["target"]: entry[key] for entry in report["entries"]}


def test_read_only_commands_report_the_new_standard(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    before = tree(root)

    code, gaps, drift = adopt_check(root)
    assert (code, gaps) == (1, ["docs/ideas/"])
    assert {target: status for target, status in drift.items() if status != "presence-only"} == dict.fromkeys(
        CHANGED, "changed"
    )

    code, plan = run("plan", str(root))
    assert code == 1
    assert {target: status for target, status in statuses(plan).items() if status != "in-sync"} == {
        "AGENTS.md": "content-drift",
        DOCS_INDEX: "would-create",
        "docs/decisions/README.md": "content-drift",
        IDEAS: "would-create",
        "docs/architecture/README.md": "content-drift",
    }

    for command, drifted in ((("plan", str(root), "--ownership"), "content-drift"), (("drift", str(root)), "changed")):
        code, report = run(*command)
        assert code == 1
        found = statuses(report)
        assert {target for target, status in found.items() if status not in {"in-sync", "presence-only"}} == set(CHANGED)
        assert {found[target] for target in CHANGED} == {drifted}
        assert DOCS_INDEX not in found and IDEAS not in found

    code, dry_run = run("adopt", str(root))
    assert (code, dry_run["complete"], dry_run["writes"]) == (0, True, CHANGED)
    actions = statuses(dry_run, "action")
    assert (actions[DOCS_INDEX], actions[IDEAS]) == ("not-managed", "not-managed")
    assert tree(root) == before


@pytest.mark.parametrize("ownership", [True, False], ids=["recorded", "unrecorded"])
def test_apply_rerenders_the_changed_regions_and_never_creates_the_new_docs(tmp_path: Path, ownership: bool) -> None:
    root = pre_change_repo(tmp_path, ownership=ownership)
    before = tree(root)

    code, applied = run("adopt", str(root), "--apply")
    assert (code, applied["complete"], applied["writes"]) == (0, True, CHANGED)
    actions = statuses(applied, "action")
    assert (actions[DOCS_INDEX], actions[IDEAS]) == ("not-managed", "not-managed")
    after = tree(root)
    assert after.keys() == before.keys()
    assert {name for name in before if before[name] != after[name]} == set(CHANGED)
    assert b"`docs/ideas/` \xe2\x80\x94" not in after["docs/architecture/README.md"]

    code, gaps, _ = adopt_check(root)
    assert (code, gaps) == (1, ["docs/ideas/"])


def test_a_hand_made_ideas_readme_closes_the_level_1_gap(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    assert run("adopt", str(root), "--apply")[0] == 0
    (root / "docs/ideas").mkdir()
    (root / IDEAS).write_text("# Ideas\n")

    code, gaps, drift = adopt_check(root)
    assert (code, gaps) == (0, [])
    assert set(drift.values()) == {"presence-only"}
    for command in (("plan", str(root), "--ownership"), ("drift", str(root)), ("adopt", str(root))):
        assert run(*command)[0] == 0, command

    code, plan = run("plan", str(root))
    assert code == 1
    assert {target: status for target, status in statuses(plan).items() if status != "in-sync"} == {
        DOCS_INDEX: "would-create",
        IDEAS: "unfenced",
    }
