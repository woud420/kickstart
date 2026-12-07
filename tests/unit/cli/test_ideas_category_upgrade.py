"""A repository generated before the docs index and `docs/ideas/` joined the standard, after upgrading kickstart."""

import json
import os
from pathlib import Path
import shutil

from jsonschema import Draft202012Validator
import pytest
from typer.testing import CliRunner

from src.cli.main import app
from src.generator.markers import find_fenced_region
from src.generator.service import ServiceGenerator

runner = CliRunner()

MANIFEST = ".kickstart/scaffold.json"
DOCS_INDEX = "docs/README.md"
IDEAS = "docs/ideas/README.md"
ARCHITECTURE = "docs/architecture/README.md"
CHANGED = ["AGENTS.md", "docs/decisions/README.md", ARCHITECTURE]
WRITES = ["AGENTS.md", DOCS_INDEX, "docs/decisions/README.md", IDEAS, ARCHITECTURE, MANIFEST]
IDS = {DOCS_INDEX: "docs-index", IDEAS: "ideas-readme"}
IDEAS_LAYOUT_LINE = "- `docs/ideas/` — proposals, experiments, and future directions\n".encode()
SCHEMA = Path(__file__).resolve().parents[3] / "docs/contracts/scaffold-4.0.schema.json"
FIVE_COMMANDS = [("adopt", "--check"), ("plan",), ("plan", "--ownership"), ("drift",), ("adopt",)]


def swap(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert text.count(old) == 1, (path, old)
    path.write_text(text.replace(old, new))


def pre_change_repo(tmp_path: Path, *, ownership: bool = True, regions: bool = True) -> Path:
    """A service as kickstart 0.4.6 left it; ``regions=False`` keeps the current render of every other doc."""
    ServiceGenerator("api", "python", False, {}, root=str(tmp_path)).create()
    root = tmp_path / "api"
    (root / DOCS_INDEX).unlink()
    shutil.rmtree(root / "docs/ideas")
    payload = json.loads((root / MANIFEST).read_text())
    del payload["ownership"][DOCS_INDEX], payload["ownership"][IDEAS]
    if not ownership:
        del payload["ownership"]
    (root / MANIFEST).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    if not regions:
        return root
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
    architecture = root / ARCHITECTURE
    swap(architecture, " and proposals in `docs/ideas/`.\n", ".\n")
    swap(architecture, IDEAS_LAYOUT_LINE.decode(), "")
    return root


def fresh_repo(tmp_path: Path) -> Path:
    """The same service as the current kickstart generates it."""
    (tmp_path / "fresh").mkdir()
    ServiceGenerator("api", "python", False, {}, root=str(tmp_path / "fresh")).create()
    return tmp_path / "fresh/api"


def record(root: Path, entries: dict[str, str]) -> None:
    payload = json.loads((root / MANIFEST).read_text())
    payload["ownership"].update(entries)
    (root / MANIFEST).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def tree(root: Path) -> dict[str, bytes | str]:
    """Every path below ``root``: a file's bytes, `dir`, or `-> target` for a symlink."""
    return {
        str(p.relative_to(root)): f"-> {os.readlink(p)}" if p.is_symlink() else "dir" if p.is_dir() else p.read_bytes()
        for p in root.rglob("*")
    }


def run(*args: str) -> tuple[int, dict]:
    result = runner.invoke(app, [*args, "--json"])
    return result.exit_code, json.loads(result.output)


def run_all(root: Path) -> dict[str, int]:
    return {" ".join(command): run(command[0], str(root), *command[1:])[0] for command in FIVE_COMMANDS}


def adopt_check(root: Path) -> tuple[int, list[str], dict[str, str]]:
    code, report = run("adopt", str(root), "--check")
    gaps = [artifact["path"] for artifact in report["artifacts"] if artifact["issue"] or not artifact["present"]]
    findings = {entry["target"]: entry["status"] for entry in report["drift"]["entries"] if entry["status"] != "in-sync"}
    return code, gaps, findings


def statuses(report: dict, key: str = "status") -> dict[str, str]:
    return {entry["target"]: entry[key] for entry in report["entries"]}


def ownership(root: Path) -> dict[str, str]:
    return json.loads((root / MANIFEST).read_text())["ownership"]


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
        ARCHITECTURE: "content-drift",
    }

    for command, drifted in ((("plan", str(root), "--ownership"), "content-drift"), (("drift", str(root)), "changed")):
        code, report = run(*command)
        assert code == 1
        found = statuses(report)
        assert {target for target, status in found.items() if status not in {"in-sync", "presence-only"}} == set(CHANGED)
        assert {found[target] for target in CHANGED} == {drifted}
        assert DOCS_INDEX not in found and IDEAS not in found

    code, dry_run = run("adopt", str(root))
    assert (code, dry_run["mode"], dry_run["complete"], dry_run["writes"]) == (0, "dry-run", True, WRITES)
    actions = statuses(dry_run, "action")
    assert (actions[DOCS_INDEX], actions[IDEAS]) == ("create", "create")
    assert tree(root) == before


def test_apply_creates_and_records_both_docs_as_a_fresh_generation_writes_them(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    standard = tree(fresh_repo(tmp_path))

    code, applied = run("adopt", str(root), "--apply")
    assert (code, applied["mode"], applied["complete"], applied["writes"]) == (0, "apply", True, WRITES)
    assert {target: action for target, action in statuses(applied, "action").items() if action != "current"} == {
        "AGENTS.md": "rerendered",
        DOCS_INDEX: "created",
        "docs/decisions/README.md": "rerendered",
        IDEAS: "created",
        ARCHITECTURE: "rerendered",
    }

    after = tree(root)
    assert after.keys() == standard.keys()
    assert {name for name in standard if after[name] != standard[name]} == {ARCHITECTURE}
    assert after[MANIFEST] == standard[MANIFEST]
    assert {target: ownership(root)[target] for target in IDS} == IDS
    Draft202012Validator(json.loads(SCHEMA.read_text())).validate(json.loads(after[MANIFEST]))
    fenced, fresh_fenced = (find_fenced_region(tree_[ARCHITECTURE].decode(), "architecture-readme")
                            for tree_ in (after, standard))
    assert fenced is not None and fresh_fenced is not None and fenced.inner == fresh_fenced.inner
    assert after[ARCHITECTURE] == standard[ARCHITECTURE].replace(IDEAS_LAYOUT_LINE, b"")
    assert set(run_all(root).values()) == {0}

    code, again = run("adopt", str(root), "--apply")
    assert (code, again["writes"], set(statuses(again, "action").values())) == (0, [], {"current"})
    assert tree(root) == after


def test_json_reports_the_new_actions_with_the_full_doc_as_added(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    fresh = fresh_repo(tmp_path)

    for flags, action, detail in (
        ((), "create", "new to the standard; --apply also records it as {id} in .kickstart/scaffold.json"),
        (("--apply",), "created", "recorded as {id} in .kickstart/scaffold.json"),
    ):
        report = run("adopt", str(root), *flags)[1]
        entries = {entry["target"]: entry for entry in report["entries"]}
        for target, artifact in IDS.items():
            lines = (fresh / target).read_text().splitlines(keepends=True)
            diff = f"--- current/{target}\n+++ standard/{target}\n@@ -0,0 +1,{len(lines)} @@\n"
            assert entries[target] == {
                "artifact": artifact,
                "target": target,
                "action": action,
                "detail": detail.format(id=artifact),
                "diff": diff + "".join(f"+{line}" for line in lines),
            }


def test_the_human_dry_run_lists_the_docs_and_the_manifest_it_writes(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    result = runner.invoke(app, ["adopt", str(root)])
    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert f"create {DOCS_INDEX} (new to the standard; --apply also records it as docs-index in {MANIFEST})" in text
    assert "+<!-- kickstart:begin ideas-readme -->" in result.output
    assert f"Ready; pass --apply to write {', '.join(WRITES)}." in text


def test_without_ownership_records_apply_creates_both_docs_and_leaves_the_manifest(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path, ownership=False)
    standard = tree(fresh_repo(tmp_path))
    manifest = (root / MANIFEST).read_bytes()

    code, planned = run("adopt", str(root))
    assert (code, planned["complete"], planned["writes"]) == (0, True, WRITES[:-1])
    assert statuses(planned, "detail")[DOCS_INDEX] == (
        f"new to the standard; {MANIFEST} records no ownership, so --apply creates it without recording it"
    )

    code, applied = run("adopt", str(root), "--apply")
    assert (code, applied["complete"], applied["writes"]) == (0, True, WRITES[:-1])
    actions = statuses(applied, "action")
    assert (actions[DOCS_INDEX], actions[IDEAS]) == ("created", "created")
    assert statuses(applied, "detail")[IDEAS] == f"not recorded; {MANIFEST} has no ownership records"
    assert (root / MANIFEST).read_bytes() == manifest
    assert ((root / DOCS_INDEX).read_bytes(), (root / IDEAS).read_bytes()) == (standard[DOCS_INDEX], standard[IDEAS])

    code, gaps, _ = adopt_check(root)
    assert (code, gaps) == (0, [])
    assert (run("plan", str(root))[0], run("adopt", str(root))[0]) == (0, 0)

    code, again = run("adopt", str(root), "--apply")
    assert (code, again["writes"], set(statuses(again, "action").values())) == (0, [], {"current"})


def test_without_ownership_records_a_created_doc_is_kept_current_and_recreated_when_removed(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path, ownership=False)
    assert run("adopt", str(root), "--apply")[0] == 0
    index = (root / DOCS_INDEX).read_bytes()

    swap(root / DOCS_INDEX, "Durable project documentation", "Project documentation")
    code, planned = run("adopt", str(root))
    assert (code, planned["writes"], statuses(planned, "action")[DOCS_INDEX]) == (0, [DOCS_INDEX], "rerender")
    assert run("adopt", str(root), "--apply")[1]["writes"] == [DOCS_INDEX]
    assert (root / DOCS_INDEX).read_bytes() == index

    (root / DOCS_INDEX).unlink()
    code, planned = run("adopt", str(root))
    assert (code, planned["writes"], statuses(planned, "action")[DOCS_INDEX]) == (0, [DOCS_INDEX], "create")


def test_without_ownership_records_a_file_with_a_broken_fence_is_the_projects_own(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path, ownership=False)
    own = "# Our docs\n<!-- kickstart:begin docs-index -->\n"
    (root / DOCS_INDEX).write_text(own)

    code, applied = run("adopt", str(root), "--apply")
    assert (code, applied["complete"], applied["writes"]) == (0, True, [*CHANGED[:2], IDEAS, ARCHITECTURE])
    assert statuses(applied, "action")[DOCS_INDEX] == "not-managed"
    assert (root / DOCS_INDEX).read_text() == own


@pytest.mark.parametrize("recorded", [True, False])
@pytest.mark.parametrize("target", [DOCS_INDEX, IDEAS])
@pytest.mark.parametrize("kind", ["file", "directory", "symlink", "dangling-symlink"])
def test_an_unlisted_path_that_exists_is_never_written(tmp_path: Path, kind: str, target: str, recorded: bool) -> None:
    root = pre_change_repo(tmp_path, ownership=recorded)
    path, other = root / target, IDEAS if target == DOCS_INDEX else DOCS_INDEX
    path.parent.mkdir(exist_ok=True)
    elsewhere = tmp_path / "elsewhere.md"
    if kind == "file":
        path.write_text("# Our own docs\n")
    elif kind == "directory":
        path.mkdir()
        (path / "notes.md").write_text("Notes.\n")
    else:
        if kind == "symlink":
            elsewhere.write_text("# Shared docs\n")
        path.symlink_to(elsewhere)
    kept = {name: content for name, content in tree(root).items() if name.startswith(target)}

    code, applied = run("adopt", str(root), "--apply")
    assert code == 0
    actions = statuses(applied, "action")
    assert (actions[target], actions[other]) == ("not-managed", "created")
    assert {name: content for name, content in tree(root).items() if name.startswith(target)} == kept
    recorded_now = json.loads((root / MANIFEST).read_text()).get("ownership")
    assert recorded_now is None if not recorded else target not in recorded_now and recorded_now[other] == IDS[other]
    assert elsewhere.read_text() == "# Shared docs\n" if kind == "symlink" else not elsewhere.exists()


def test_a_projects_own_docs_index_stays_its_own_and_the_ideas_doc_is_still_created(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    (root / DOCS_INDEX).write_text("# Our documentation\n")

    code, applied = run("adopt", str(root), "--apply")
    assert (code, applied["writes"]) == (0, [*CHANGED[:2], IDEAS, ARCHITECTURE, MANIFEST])
    assert (root / DOCS_INDEX).read_text() == "# Our documentation\n"
    assert DOCS_INDEX not in ownership(root) and ownership(root)[IDEAS] == "ideas-readme"
    assert run_all(root) == {"adopt --check": 0, "plan": 1, "plan --ownership": 0, "drift": 0, "adopt": 0}
    plan = run("plan", str(root))[1]
    assert {target: status for target, status in statuses(plan).items() if status != "in-sync"} == {
        DOCS_INDEX: "unfenced"
    }


@pytest.mark.parametrize("target", [DOCS_INDEX, IDEAS])
def test_a_path_recorded_as_seed_is_never_created(tmp_path: Path, target: str) -> None:
    root = pre_change_repo(tmp_path)
    record(root, {target: "seed"})

    code, applied = run("adopt", str(root), "--apply")
    assert code == 0
    assert statuses(applied, "action")[target] == "not-managed" and target not in applied["writes"]
    assert not (root / target).exists()
    assert ownership(root)[target] == "seed"


def test_a_path_recorded_as_managed_but_missing_is_reported_and_never_created(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    record(root, {IDEAS: "ideas-readme"})

    for flags, created in (((), "create"), (("--apply",), "created")):
        code, report = run("adopt", str(root), *flags)
        assert (code, report["complete"]) == (1, False)
        actions = statuses(report, "action")
        assert (actions[IDEAS], actions[DOCS_INDEX]) == ("missing", created)
    assert not (root / "docs/ideas").exists()
    assert ownership(root)[IDEAS] == "ideas-readme" and ownership(root)[DOCS_INDEX] == "docs-index"


@pytest.mark.parametrize(
    ("odd", "detail"),
    [
        ("file", "docs/ideas exists and is not a directory"),
        ("symlink", "docs/ideas is a symlink; this command never creates a file through one"),
    ],
)
def test_an_odd_parent_blocks_creation_and_is_left_for_the_project(tmp_path: Path, odd: str, detail: str) -> None:
    root = pre_change_repo(tmp_path)
    shared = tmp_path / "shared-ideas"
    shared.mkdir()
    if odd == "file":
        (root / "docs/ideas").write_text("Ideas live in the tracker.\n")
    else:
        (root / "docs/ideas").symlink_to(shared, target_is_directory=True)
    kept = tree(root)["docs/ideas"]

    for flags in ((), ("--apply",)):
        code, report = run("adopt", str(root), *flags)
        assert (code, report["complete"]) == (1, False)
        entry = next(entry for entry in report["entries"] if entry["target"] == IDEAS)
        assert (entry["action"], entry["detail"], entry["diff"]) == ("blocked", detail, "")
        assert IDEAS not in report["writes"] and MANIFEST in report["writes"]
    assert tree(root)["docs/ideas"] == kept and list(shared.iterdir()) == []
    assert IDEAS not in ownership(root) and ownership(root)[DOCS_INDEX] == "docs-index"
    human = runner.invoke(app, ["adopt", str(root)])
    assert human.exit_code == 1
    assert f"blocked {IDEAS} ({detail})" in " ".join(human.output.split())
    assert f"Left for the project: {IDEAS}." in " ".join(human.output.split())


def test_a_failed_manifest_write_exits_2_and_removes_the_created_docs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = pre_change_repo(tmp_path)
    before = tree(root)
    replace_file = os.replace

    def deny_manifest(source: str, target: Path) -> None:
        if str(target).endswith(MANIFEST):
            raise PermissionError("test denied")
        replace_file(source, target)

    monkeypatch.setattr(os, "replace", deny_manifest)
    result = runner.invoke(app, ["adopt", str(root), "--apply"])
    assert result.exit_code == 2
    assert " ".join(result.output.split()) == (
        f"cannot create {DOCS_INDEX}, {IDEAS}: cannot replace {MANIFEST}: test denied; {MANIFEST} is unchanged; "
        f"already re-rendered {', '.join(CHANGED)}; removed every doc and directory this run created, "
        "so rerun the command to finish"
    )
    after = tree(root)
    assert after.keys() == before.keys()
    assert {name for name in before if before[name] != after[name]} == set(CHANGED)

    monkeypatch.setattr(os, "replace", replace_file)
    assert run("adopt", str(root), "--apply")[1]["writes"] == [DOCS_INDEX, IDEAS, MANIFEST]
    assert set(run_all(root).values()) == {0}
