"""A repository generated before `docs/plans/` joined the standard, after upgrading kickstart."""

import json
from pathlib import Path
import shutil

from jsonschema import Draft202012Validator
import pytest
from typer.testing import CliRunner

from src.cli.main import app
from tests.unit.cli.test_adopt_apply import KINDS, Kind

runner = CliRunner()

MANIFEST = ".kickstart/scaffold.json"
DOCS_INDEX = "docs/README.md"
IDEAS = "docs/ideas/README.md"
PLANS = "docs/plans/README.md"
ARCHITECTURE = "docs/architecture/README.md"
CHANGED = ["AGENTS.md", DOCS_INDEX]
WRITES = ["AGENTS.md", DOCS_INDEX, PLANS, MANIFEST]
SCHEMA = Path(__file__).resolve().parents[3] / "docs/contracts/scaffold-4.0.schema.json"
FIVE_COMMANDS = [("adopt", "--check"), ("plan",), ("plan", "--ownership"), ("drift",), ("adopt",)]
ADDED_TEXT = (
    "- Use `docs/plans/` for execution plans; plans are snapshots whose durable content graduates into "
    "contracts, decisions, and architecture.\n",
    "- The repository root holds entry points and build files only; specifications and plans live under `docs/`.\n",
    "- `docs/plans/README.md`\n",
    "- [Plans](plans/README.md) — execution plans for accepted work; each is a snapshot whose durable content "
    "graduates into contracts, decisions, and architecture.\n",
    "\nSpecifications and plans live here, not at the repository root, which holds entry points and build files "
    "only: a specification belongs in `contracts/` or `architecture/`, a plan in `plans/`.\n",
    "- `docs/plans/` — execution plans for accepted work\n",
)
SERVICE = next(kind for kind in KINDS if kind.slug == "service")


def generate(kind: Kind, parent: Path) -> Path:
    parent.mkdir()
    kind.create(parent)
    return parent / "p"


def write_manifest(root: Path, payload: dict) -> None:
    (root / MANIFEST).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def pre_plans_repo(tmp_path: Path, kind: Kind = SERVICE, ownership: str = "recorded") -> Path:
    """The project as kickstart left it just before `docs/plans/`; ``ownership`` is recorded, none or empty."""
    root = generate(kind, tmp_path / "old")
    shutil.rmtree(root / "docs/plans")
    for target in ("AGENTS.md", DOCS_INDEX, ARCHITECTURE):
        path = root / target
        text = path.read_text()
        for added in ADDED_TEXT:
            assert text.count(added) <= 1, (target, added)
            text = text.replace(added, "")
        path.write_text(text)
    payload = json.loads((root / MANIFEST).read_text())
    del payload["ownership"][PLANS]
    if ownership == "none":
        del payload["ownership"]
    elif ownership == "empty":
        payload["ownership"] = {}
    write_manifest(root, payload)
    return root


def run(*args: str) -> tuple[int, dict]:
    result = runner.invoke(app, [*args, "--json"])
    return result.exit_code, json.loads(result.output)


def run_all(root: Path) -> dict[str, int]:
    return {" ".join(command): run(command[0], str(root), *command[1:])[0] for command in FIVE_COMMANDS}


def statuses(report: dict, key: str = "status") -> dict[str, str]:
    return {entry["target"]: entry[key] for entry in report["entries"]}


def gaps(root: Path) -> tuple[int, list[str]]:
    code, report = run("adopt", str(root), "--check")
    return code, [artifact["path"] for artifact in report["artifacts"] if artifact["issue"] or not artifact["present"]]


def test_read_only_commands_report_the_new_standard(tmp_path: Path) -> None:
    root = pre_plans_repo(tmp_path)
    manifest = (root / MANIFEST).read_bytes()

    assert gaps(root) == (1, ["docs/plans/"])
    code, plan = run("plan", str(root))
    assert code == 1
    assert {target: status for target, status in statuses(plan).items() if status != "in-sync"} == {
        "AGENTS.md": "content-drift",
        DOCS_INDEX: "content-drift",
        PLANS: "would-create",
    }
    code, drift = run("drift", str(root))
    assert code == 1
    assert {target: status for target, status in statuses(drift).items() if status not in {"in-sync", "presence-only"}} == (
        dict.fromkeys(CHANGED, "changed")
    )

    code, dry_run = run("adopt", str(root))
    assert (code, dry_run["complete"], dry_run["writes"]) == (0, True, WRITES)
    assert statuses(dry_run, "action")[PLANS] == "create"
    assert statuses(dry_run, "detail")[PLANS] == f"new to the standard; --apply also records it as plans-readme in {MANIFEST}"
    assert not (root / "docs/plans").exists() and (root / MANIFEST).read_bytes() == manifest


@pytest.mark.parametrize("kind", KINDS, ids=[kind.slug for kind in KINDS])
def test_apply_brings_the_project_to_a_fresh_generation(tmp_path: Path, kind: Kind) -> None:
    root = pre_plans_repo(tmp_path, kind)
    fresh = generate(kind, tmp_path / "fresh")

    code, applied = run("adopt", str(root), "--apply")
    assert (code, applied["complete"], applied["writes"]) == (0, True, WRITES)
    assert {target: action for target, action in statuses(applied, "action").items() if action != "current"} == {
        "AGENTS.md": "rerendered",
        DOCS_INDEX: "rerendered",
        PLANS: "created",
    }
    for target in (MANIFEST, *CHANGED, PLANS):
        assert (root / target).read_bytes() == (fresh / target).read_bytes(), target
    Draft202012Validator(json.loads(SCHEMA.read_text())).validate(json.loads((root / MANIFEST).read_text()))
    assert set(run_all(root).values()) == {0}

    code, again = run("adopt", str(root), "--apply")
    assert (code, again["writes"], set(statuses(again, "action").values())) == (0, [], {"current"})


def test_without_ownership_records_apply_creates_the_doc_and_leaves_the_manifest(tmp_path: Path) -> None:
    root = pre_plans_repo(tmp_path, ownership="none")
    fresh = generate(SERVICE, tmp_path / "fresh")
    manifest = (root / MANIFEST).read_bytes()

    code, applied = run("adopt", str(root), "--apply")
    assert (code, applied["complete"], applied["writes"]) == (0, True, WRITES[:-1])
    assert statuses(applied, "detail")[PLANS] == f"not recorded; {MANIFEST} has no ownership records"
    assert (root / MANIFEST).read_bytes() == manifest
    assert (root / PLANS).read_bytes() == (fresh / PLANS).read_bytes()
    assert run_all(root) == {"adopt --check": 0, "plan": 0, "plan --ownership": 1, "drift": 1, "adopt": 0}


def test_an_empty_ownership_map_is_offered_only_the_missing_doc(tmp_path: Path) -> None:
    root = pre_plans_repo(tmp_path, ownership="empty")

    code, applied = run("adopt", str(root), "--apply")
    assert (code, applied["writes"]) == (0, [PLANS, MANIFEST])
    assert {target: action for target, action in statuses(applied, "action").items() if action != "not-managed"} == {
        PLANS: "created"
    }
    assert json.loads((root / MANIFEST).read_text())["ownership"] == {PLANS: "plans-readme"}
    assert set(run_all(root).values()) == {0}
    plan = run("plan", str(root))[1]
    assert {target: status for target, status in statuses(plan).items() if status != "not-managed"} == {
        PLANS: "in-sync"
    }


def test_a_plans_path_recorded_as_seed_is_never_created(tmp_path: Path) -> None:
    root = pre_plans_repo(tmp_path)
    payload = json.loads((root / MANIFEST).read_text())
    payload["ownership"][PLANS] = "seed"
    write_manifest(root, payload)

    code, applied = run("adopt", str(root), "--apply")
    assert (code, applied["writes"], statuses(applied, "action")[PLANS]) == (0, CHANGED, "not-managed")
    assert not (root / "docs/plans").exists()
    assert gaps(root) == (1, ["docs/plans/"])


def test_a_repository_without_any_added_doc_gets_all_three_in_one_run(tmp_path: Path) -> None:
    root = generate(SERVICE, tmp_path / "old")
    fresh = generate(SERVICE, tmp_path / "fresh")
    payload = json.loads((root / MANIFEST).read_text())
    for target in (DOCS_INDEX, IDEAS, PLANS):
        (root / target).unlink()
        del payload["ownership"][target]
    write_manifest(root, payload)

    code, applied = run("adopt", str(root), "--apply")
    assert (code, applied["writes"]) == (0, [DOCS_INDEX, IDEAS, PLANS, MANIFEST])
    assert (root / MANIFEST).read_bytes() == (fresh / MANIFEST).read_bytes()
    assert set(run_all(root).values()) == {0}
