"""`kickstart adopt [--apply]` re-renders managed regions to the current standard.

The repositories here are generated in-process with the current generators and
then aged into the format an older kickstart wrote, so every assertion compares
against what the current standard renders.
"""

import json
import os
import re
from collections.abc import Callable
from pathlib import Path

import pytest

from src.generator.changes import region_rerender
from src.generator.changes.region_rerender import RerenderEntry, apply_rerender, carry_layout_over, plan_rerender
from src.generator.inspection.adoption import inspect_repo
from src.generator.inspection.docs_plan import inspect_docs
from src.generator.inspection.drift import inspect_drift
from src.generator.inspection.ownership_check import inspect_ownership
from src.generator.managed_docs.markers import end_marker, find_fenced_region
from src.generator.managed_docs.projections import architecture_readme_content, managed_docs_projections
from src.generator.manifest.scaffold_contract import ScaffoldArtifacts, ScaffoldContract
from src.generator.monorepo import SystemGenerator
from src.generator.planning.layouts import ARCHITECTURE_LAYOUT_OWNERSHIP
from src.generator.service import ServiceGenerator
from src.utils.errors import MarkerError, RegionRerenderError
from tests.unit.cli.test_ideas_category_upgrade import DOCS_INDEX, IDEAS, pre_change_repo

MANIFEST = ".kickstart/scaffold.json"
ARCHITECTURE = "docs/architecture/README.md"
END = end_marker("architecture-readme") + "\n"


def service(root: Path, name: str = "api") -> Path:
    ServiceGenerator(name, "python", False, {}, root=str(root), auth="jwt").create()
    return root / name


def system(root: Path, name: str = "platform") -> Path:
    SystemGenerator(name, False, {}, root=str(root)).create()
    return root / name


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file() and not p.is_symlink()}


def changed(before: dict[str, bytes], after: dict[str, bytes]) -> set[str]:
    assert before.keys() == after.keys()
    return {name for name in before if before[name] != after[name]}


def manifest(root: Path) -> dict:
    return json.loads((root / MANIFEST).read_text())


def save(root: Path, payload: dict) -> None:
    (root / MANIFEST).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def legacy_readme(fresh: str) -> str:
    """The architecture README the way kickstart 0.4.6 wrote it: one fence and nothing below it.

    The fence holds the title, the intro, the `## Layout` list (without the
    ownership note), Selected Capabilities when recorded, and Start Here, whose
    entrypoint line pointed a system at `src/` too.
    """
    fenced, _, owned = fresh.partition(END)
    entries = owned.split(f"{ARCHITECTURE_LAYOUT_OWNERSHIP}\n\n", 1)[1]
    intro, _, sections = fenced.partition("\n\n## ")
    legacy = f"{intro}\n\n## Layout\n\n{entries}\n## {sections}"
    legacy = re.sub(r"^- Entrypoint: none at the system root\..*$", "- Entrypoint: see `src/`", legacy, flags=re.M)
    return legacy + END


def layout_entries(text: str) -> list[str]:
    section = text.split("## Layout\n", 1)[1]
    return [line for line in section.split("\n## ", 1)[0].splitlines() if line.startswith("- ")]


def actions(entries: tuple[RerenderEntry, ...]) -> dict[str, str]:
    return {entry.target: entry.action for entry in entries}


def all_clean(root: Path) -> bool:
    """`kickstart plan`, `plan --ownership`, `kickstart drift` and `adopt --check` all pass."""
    return (
        inspect_docs(root).in_sync
        and inspect_ownership(root).in_sync
        and inspect_drift(root).in_sync
        and inspect_repo(root).complete
    )


@pytest.mark.parametrize("generate", [service, system], ids=["service", "system"])
def test_legacy_readme_moves_its_layout_list_below_the_fence_and_comes_out_clean(
    tmp_path: Path, generate: Callable[[Path], Path]
) -> None:
    root = generate(tmp_path)
    readme = root / ARCHITECTURE
    fresh = readme.read_bytes()
    legacy = legacy_readme(fresh.decode())
    region = find_fenced_region(legacy, "architecture-readme")
    assert region is not None and "## Layout" in region.inner and "- Entrypoint: see `src/`" in region.inner
    assert legacy.endswith(END)
    readme.write_text(legacy)
    entries = layout_entries(legacy)
    assert entries and not all_clean(root)

    before = tree(root)
    report = plan_rerender(root)
    assert tree(root) == before
    assert report.complete and report.writes == (ARCHITECTURE,)
    planned = next(entry for entry in report.entries if entry.target == ARCHITECTURE)
    assert planned.detail == "moves the fenced Layout list below the fence, unchanged"
    assert "+<!-- kickstart:end architecture-readme -->" in planned.diff

    applied = apply_rerender(report)
    after = tree(root)
    assert applied.applied and applied.writes == (ARCHITECTURE,)
    assert changed(before, after) == {ARCHITECTURE}
    text = readme.read_text()
    fenced = find_fenced_region(text, "architecture-readme")
    payload = manifest(root)
    standard = architecture_readme_content(ScaffoldContract.from_manifest(payload), payload["project"]["name"])
    assert fenced is not None and fenced.inner == standard
    below = text.partition(END)[2]
    assert below.startswith(f"\n## Layout\n\n{ARCHITECTURE_LAYOUT_OWNERSHIP}\n\n")
    assert layout_entries(below) == entries
    assert readme.read_bytes() == fresh
    assert all_clean(root)

    again = plan_rerender(root)
    assert again.writes == () and set(actions(again.entries).values()) == {"current"}
    assert apply_rerender(again).writes == ()
    assert tree(root) == after


def test_existing_layout_below_the_fence_is_not_duplicated(tmp_path: Path) -> None:
    root = service(tmp_path)
    readme = root / ARCHITECTURE
    own = "\n## Layout\n\n- `src/` — our own, current list\n\nMore notes.\n"
    readme.write_text(legacy_readme(readme.read_text()) + own)

    report = plan_rerender(root)
    planned = next(entry for entry in report.entries if entry.target == ARCHITECTURE)
    assert planned.detail == "drops the fenced Layout list: a Layout section already exists below the fence"
    apply_rerender(report)

    text = readme.read_text()
    assert text.count("## Layout") == 1
    assert text.partition(END)[2] == own
    assert all_clean(root)


def test_an_edited_fence_is_restored_and_text_outside_it_stays_byte_identical(tmp_path: Path) -> None:
    root = service(tmp_path)
    agents = root / "AGENTS.md"
    standard = agents.read_text()
    above, below = "Our preface.\n\n", "\n## Team conventions\n\nUser-owned notes.\n"
    agents.write_text(above + standard.replace("## Validation", "## Validation (hand edit)") + below)
    agents.chmod(0o640)
    before = tree(root)

    report = plan_rerender(root)
    assert {target for target, action in actions(report.entries).items() if action != "current"} == {"AGENTS.md"}
    assert "-## Validation (hand edit)" in report.entries[0].diff
    apply_rerender(report)

    assert changed(before, tree(root)) == {"AGENTS.md"}
    assert agents.read_text() == above + standard + below
    assert agents.stat().st_mode & 0o777 == 0o640
    assert all_clean(root)


def test_seed_unfenced_and_missing_docs_are_left_alone_and_reported(tmp_path: Path) -> None:
    root = service(tmp_path)
    payload = manifest(root)
    payload["ownership"]["docs/decisions/README.md"] = "seed"
    save(root, payload)
    decisions, contracts, operations, agents = (
        root / target for target in ("docs/decisions/README.md", "docs/contracts/README.md",
                                     "docs/operations/README.md", "AGENTS.md")
    )
    decisions.write_text(decisions.read_text().replace("Record architecture", "Write down architecture"))
    contracts.write_text("".join(line for line in contracts.read_text().splitlines(True) if "kickstart:" not in line))
    operations.unlink()
    agents.write_text(agents.read_text().replace("## Validation", "## Validation (hand edit)"))
    before = tree(root)

    report = plan_rerender(root)
    assert actions(report.entries) == {
        "AGENTS.md": "rerender",
        "CLAUDE.md": "current",
        ".agents/skills/README.md": "current",
        "docs/README.md": "current",
        "docs/contracts/README.md": "unfenced",
        "docs/operations/README.md": "missing",
        "docs/decisions/README.md": "not-managed",
        "docs/ideas/README.md": "current",
        "docs/plans/README.md": "current",
        ARCHITECTURE: "current",
    }
    assert not report.complete
    assert [entry.target for entry in report.findings] == ["docs/contracts/README.md", "docs/operations/README.md"]

    applied = apply_rerender(report)
    assert not applied.complete and applied.writes == ("AGENTS.md",)
    assert changed(before, tree(root)) == {"AGENTS.md"}
    assert not operations.exists()


def test_a_seed_doc_alone_leaves_nothing_to_report(tmp_path: Path) -> None:
    root = service(tmp_path)
    payload = manifest(root)
    payload["ownership"]["AGENTS.md"] = "seed"
    del payload["ownership"]["CLAUDE.md"]
    save(root, payload)
    for target in ("AGENTS.md", "CLAUDE.md"):
        path = root / target
        path.write_text(path.read_text().replace("Agent", "Our agent"))
    before = tree(root)

    report = apply_rerender(plan_rerender(root))
    assert report.complete and report.writes == ()
    assert actions(report.entries)["AGENTS.md"] == actions(report.entries)["CLAUDE.md"] == "not-managed"
    assert tree(root) == before


def test_unrecorded_ownership_keeps_the_legacy_fence_scope(tmp_path: Path) -> None:
    root = service(tmp_path)
    payload = manifest(root)
    del payload["ownership"]
    save(root, payload)
    agents = root / "AGENTS.md"
    agents.write_text(agents.read_text().replace("## Validation", "## Validation (hand edit)"))

    assert apply_rerender(plan_rerender(root)).writes == ("AGENTS.md",)
    assert "(hand edit)" not in agents.read_text()


def test_a_schema_3_manifest_is_rendered_as_kickstart_plan_renders_it(tmp_path: Path) -> None:
    contract = ScaffoldContract(
        schema_version="3.2",
        project_kind="service",
        execution_models=("container",),
        runtime_platforms=("local",),
        artifacts=ScaffoldArtifacts(image="dockerfile"),
    )
    (tmp_path / ".kickstart").mkdir()
    (tmp_path / MANIFEST).write_text(contract.manifest_json("legacy"))
    for projection in managed_docs_projections(contract, "legacy"):
        (tmp_path / projection.target).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / projection.target).write_text(projection.content)
    agents = tmp_path / "AGENTS.md"
    agents.write_text(agents.read_text().replace("## Validation", "## Validation (hand edit)"))

    report = apply_rerender(plan_rerender(tmp_path))
    assert report.complete and report.writes == ("AGENTS.md",)
    assert inspect_docs(tmp_path).in_sync


def test_a_symlinked_doc_is_reported_and_never_followed(tmp_path: Path) -> None:
    root = service(tmp_path)
    agents = root / "AGENTS.md"
    elsewhere = tmp_path / "AGENTS-elsewhere.md"
    elsewhere.write_text(agents.read_text().replace("## Validation", "## Validation (hand edit)"))
    agents.unlink()
    agents.symlink_to(elsewhere)
    kept = elsewhere.read_bytes()

    report = apply_rerender(plan_rerender(root))
    assert actions(report.entries)["AGENTS.md"] == "unreadable" and not report.complete
    assert elsewhere.read_bytes() == kept


def test_a_doc_changed_after_planning_writes_nothing(tmp_path: Path) -> None:
    root = service(tmp_path)
    readme, agents = root / ARCHITECTURE, root / "AGENTS.md"
    readme.write_text(legacy_readme(readme.read_text()))
    agents.write_text(agents.read_text().replace("## Validation", "## Validation (hand edit)"))
    report = plan_rerender(root)
    readme.write_text(readme.read_text() + "\nA late note.\n")
    before = tree(root)

    with pytest.raises(RegionRerenderError, match="changed since planning.*no file was changed"):
        apply_rerender(report)
    assert tree(root) == before


def test_a_region_that_became_a_seed_after_planning_is_never_replaced(tmp_path: Path) -> None:
    root = service(tmp_path)
    agents = root / "AGENTS.md"
    agents.write_text(agents.read_text().replace("## Validation", "## Validation (project edit)"))
    report = plan_rerender(root)
    assert report.writes == ("AGENTS.md",)

    payload = manifest(root)
    payload["ownership"]["AGENTS.md"] = "seed"
    save(root, payload)
    before = tree(root)
    assert plan_rerender(root).writes == ()

    with pytest.raises(RegionRerenderError, match="scaffold.json changed since planning.*no file was changed"):
        apply_rerender(report)
    assert tree(root) == before


@pytest.mark.parametrize("change", ["removed", "replaced", "symlink", "directory-symlink"])
def test_a_manifest_path_changed_before_a_region_write_is_refused(tmp_path: Path, change: str) -> None:
    root = service(tmp_path)
    agents = root / "AGENTS.md"
    agents.write_text(agents.read_text().replace("## Validation", "## Validation (project edit)"))
    report = plan_rerender(root)
    assert report.writes == ("AGENTS.md",)

    path = root / MANIFEST
    if change == "removed":
        path.unlink()
    elif change == "replaced":
        replacement = tmp_path / "replacement.json"
        replacement.write_bytes(path.read_bytes())
        replacement.replace(path)
    else:
        target = path.parent if change == "directory-symlink" else path
        original = target.rename(tmp_path / target.name)
        target.symlink_to(original, target_is_directory=original.is_dir())
    before = tree(root)

    with pytest.raises(RegionRerenderError, match="make a new plan; no file was changed"):
        apply_rerender(report)
    assert tree(root) == before


def test_creation_without_ownership_still_checks_the_manifest(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path, ownership=False, regions=False)
    report = plan_rerender(root)
    assert report.writes == (DOCS_INDEX, IDEAS)
    payload = manifest(root)
    payload["ownership"] = {DOCS_INDEX: "seed", IDEAS: "seed"}
    save(root, payload)
    before = tree(root)
    assert plan_rerender(root).writes == ()

    with pytest.raises(RegionRerenderError, match="scaffold.json changed since planning.*no file was changed"):
        apply_rerender(report)
    assert tree(root) == before and not (root / "docs/ideas").exists()


def test_an_interrupted_apply_converges_on_rerun(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = service(tmp_path)
    readme, agents = root / ARCHITECTURE, root / "AGENTS.md"
    legacy = legacy_readme(readme.read_text())
    readme.write_text(legacy)
    agents.write_text(agents.read_text().replace("## Validation", "## Validation (hand edit)"))
    replace_file = os.replace

    def fail_on_readme(source: str, target: Path) -> None:
        if str(target).endswith(ARCHITECTURE):
            raise PermissionError("test denied")
        replace_file(source, target)

    monkeypatch.setattr(os, "replace", fail_on_readme)
    with pytest.raises(RegionRerenderError, match="already re-rendered AGENTS.md, so rerun the command"):
        apply_rerender(plan_rerender(root))
    assert readme.read_text() == legacy
    assert not list(root.rglob(".kickstart-adopt-*"))

    monkeypatch.setattr(os, "replace", replace_file)
    assert apply_rerender(plan_rerender(root)).writes == (ARCHITECTURE,)
    assert all_clean(root)


NEW_DOCS = f"{DOCS_INDEX}, {IDEAS}"


def deny_manifest_replace(monkeypatch: pytest.MonkeyPatch, before: Callable[[], None] = lambda: None) -> None:
    replace_file = os.replace

    def deny(source: str, target: Path) -> None:
        if str(target).endswith(MANIFEST):
            before()
            raise PermissionError("test denied")
        replace_file(source, target)

    monkeypatch.setattr(os, "replace", deny)


def test_manifest_update_pairs_the_authorizing_snapshot_with_the_planned_write(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    original = (root / MANIFEST).read_bytes()
    report = plan_rerender(root)

    update = report.manifest
    assert isinstance(update, region_rerender.ManifestUpdate)
    assert update.snapshot is report.manifest_snapshot
    assert update.snapshot.content == original
    assert update.content != original
    assert (root / MANIFEST).read_bytes() == original

    applied = apply_rerender(report)
    assert applied.manifest == update
    assert (root / MANIFEST).read_bytes() == update.content
    assert plan_rerender(root).manifest is None


def test_a_manifest_changed_after_planning_writes_nothing(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    report = plan_rerender(root)
    payload = manifest(root)
    payload["ownership"]["notes.md"] = "seed"
    save(root, payload)
    before = tree(root)

    with pytest.raises(RegionRerenderError) as raised:
        apply_rerender(report)
    assert str(raised.value) == (
        f"cannot create {NEW_DOCS}: {MANIFEST} changed since planning; make a new plan; no file was changed"
    )
    assert tree(root) == before and not (root / "docs/ideas").exists()


def test_a_doc_that_appears_after_planning_writes_nothing(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    report = plan_rerender(root)
    (root / "docs/ideas").mkdir()
    (root / IDEAS).write_text("# Our ideas\n")
    before = tree(root)

    with pytest.raises(RegionRerenderError) as raised:
        apply_rerender(report)
    assert str(raised.value) == (
        f"cannot create {NEW_DOCS}: {IDEAS} appeared since planning; make a new plan; no file was changed"
    )
    assert tree(root) == before


def test_a_failed_manifest_write_removes_the_created_docs_and_directories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = pre_change_repo(tmp_path, regions=False)
    before = tree(root)
    deny_manifest_replace(monkeypatch)

    with pytest.raises(RegionRerenderError) as raised:
        apply_rerender(plan_rerender(root))
    assert str(raised.value) == (
        f"cannot create {NEW_DOCS}: cannot replace {MANIFEST}: test denied; {MANIFEST} is unchanged; "
        "no region was re-rendered; removed every doc and directory this run created, so rerun the command to finish"
    )
    assert tree(root) == before
    assert not (root / "docs/ideas").exists() and not list(root.rglob(".kickstart-adopt-*"))


def test_a_created_directory_that_is_no_longer_empty_is_kept_and_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = pre_change_repo(tmp_path, regions=False)
    stray = root / "docs/ideas/stray.md"
    deny_manifest_replace(monkeypatch, before=lambda: stray.write_text("Written meanwhile.\n"))

    with pytest.raises(RegionRerenderError) as raised:
        apply_rerender(plan_rerender(root))
    assert str(raised.value).endswith(
        "; could not remove docs/ideas, which this run created; remove it, then rerun the command"
    )
    assert not (root / DOCS_INDEX).exists() and not (root / IDEAS).exists() and stray.exists()
    assert "docs/ideas/README.md" not in manifest(root)["ownership"]


def test_without_ownership_records_a_failed_creation_removes_what_the_run_created(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = pre_change_repo(tmp_path, ownership=False, regions=False)
    before = tree(root)
    make_directory = Path.mkdir

    def deny_ideas(self: Path, *args: object, **kwargs: object) -> None:
        if self.name == "ideas":
            raise PermissionError("test denied")
        make_directory(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "mkdir", deny_ideas)
    with pytest.raises(RegionRerenderError) as raised:
        apply_rerender(plan_rerender(root))
    assert str(raised.value) == (
        f"cannot create {NEW_DOCS}: test denied; {MANIFEST} is unchanged; no region was re-rendered; "
        "removed every doc and directory this run created, so rerun the command to finish"
    )
    assert tree(root) == before and not (root / DOCS_INDEX).exists()


def test_without_ownership_records_a_doc_that_appears_after_planning_writes_nothing(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path, ownership=False)
    report = plan_rerender(root)
    assert report.manifest is None
    (root / DOCS_INDEX).write_text("# Our docs\n")
    before = tree(root)

    with pytest.raises(RegionRerenderError) as raised:
        apply_rerender(report)
    assert str(raised.value) == (
        f"cannot create {NEW_DOCS}: {DOCS_INDEX} appeared since planning; make a new plan; no file was changed"
    )
    assert tree(root) == before


def test_invalid_new_ownership_does_not_change_the_planned_input(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    snapshot = plan_rerender(root).manifest_snapshot
    planned = json.loads(snapshot.content)
    invalid = RerenderEntry("unknown-artifact", DOCS_INDEX, "create")

    with pytest.raises(RegionRerenderError, match="cannot record the created docs"):
        region_rerender._record_created(snapshot, planned, (invalid,))
    assert planned == manifest(root)


def test_a_manifest_changed_while_planning_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = pre_change_repo(tmp_path)
    render = region_rerender.managed_docs_projections

    def render_then_edit(*args, **kwargs):
        payload = manifest(root)
        payload["ownership"]["notes.md"] = "seed"
        save(root, payload)
        return render(*args, **kwargs)

    monkeypatch.setattr(region_rerender, "managed_docs_projections", render_then_edit)
    with pytest.raises(RegionRerenderError, match=f"^{re.escape(MANIFEST)} changed while planning; make a new plan$"):
        plan_rerender(root)


@pytest.mark.parametrize("create", [True, False])
def test_a_symlinked_manifest_cannot_authorize_a_plan(tmp_path: Path, create: bool) -> None:
    root = pre_change_repo(tmp_path) if create else service(tmp_path)
    if not create:
        agents = root / "AGENTS.md"
        agents.write_text(agents.read_text().replace("## Validation", "## Validation (project edit)"))
    shared = tmp_path / "scaffold.json"
    shared.write_bytes((root / MANIFEST).read_bytes())
    (root / MANIFEST).unlink()
    (root / MANIFEST).symlink_to(shared)

    with pytest.raises(RegionRerenderError, match="needs a valid .kickstart/scaffold.json.*symlinks are refused"):
        plan_rerender(root)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
def test_a_path_that_cannot_be_inspected_blocks_creation(tmp_path: Path) -> None:
    root = pre_change_repo(tmp_path)
    docs = root / "docs"
    docs.chmod(0o600)
    try:
        report = plan_rerender(root)
    finally:
        docs.chmod(0o755)

    entries = {entry.target: entry for entry in report.entries}
    assert entries[DOCS_INDEX].action == entries[IDEAS].action == "blocked"
    assert entries[DOCS_INDEX].detail.startswith(f"cannot inspect {DOCS_INDEX}: [Errno 13]")
    assert entries[IDEAS].detail.startswith("cannot inspect docs/ideas: [Errno 13]")
    assert report.manifest is None and MANIFEST not in report.writes


def test_a_missing_or_invalid_manifest_or_target_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RegionRerenderError, match="not an existing directory"):
        plan_rerender(tmp_path / "absent")
    with pytest.raises(RegionRerenderError, match="needs a valid manifest"):
        plan_rerender(tmp_path)
    root = service(tmp_path)
    (root / MANIFEST).write_text("{broken")
    with pytest.raises(RegionRerenderError, match="needs a valid .kickstart/scaffold.json"):
        plan_rerender(root)


@pytest.mark.parametrize(
    ("language", "message"),
    [(None, "migrate --language"), ("go", "unsupported Worker project.language")],
)
def test_a_worker_manifest_that_selects_no_docs_profile_is_refused(
    tmp_path: Path, language: str | None, message: str
) -> None:
    contract = ScaffoldContract(
        schema_version="3.1",
        project_kind="worker",
        language=language,
        execution_models=("cloudflare-worker",),
        runtime_platforms=("cloudflare-workers",),
        artifacts=ScaffoldArtifacts(worker="wrangler"),
        provider_targets=("cloudflare",),
    )
    (tmp_path / ".kickstart").mkdir()
    (tmp_path / MANIFEST).write_text(contract.manifest_json("edge"))
    with pytest.raises(RegionRerenderError, match=message):
        plan_rerender(tmp_path)


BEGIN = "<!-- kickstart:begin architecture-readme -->\n"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            f"{BEGIN}# t\n\n## Layout\n\n- `a/` — A\n- `b/` — B\n{END.rstrip()}",
            f"{BEGIN}BODY\n{END}\n## Layout\n\n{ARCHITECTURE_LAYOUT_OWNERSHIP}\n\n- `a/` — A\n- `b/` — B\n",
            id="layout-last-and-no-newline-at-eof",
        ),
        pytest.param(
            f"Above.\n{BEGIN}## Layout\n\n- `a/` — A\n\nA hand note.\n### Nested\n- `b/` — B\n\n## Start Here\n{END}Below.\n",
            f"Above.\n{BEGIN}BODY\n{END}\n## Layout\n\n{ARCHITECTURE_LAYOUT_OWNERSHIP}\n\n"
            "- `a/` — A\n\nA hand note.\n### Nested\n- `b/` — B\nBelow.\n",
            id="whole-section-kept-and-outside-bytes-kept",
        ),
        pytest.param(f"{BEGIN}# t\n\n## Layout\n\n## Start Here\n{END}", f"{BEGIN}BODY\n{END}", id="empty-layout"),
        pytest.param(f"{BEGIN}# t\n{END}Notes.\n", f"{BEGIN}BODY\n{END}Notes.\n", id="no-layout"),
    ],
)
def test_carry_over_moves_only_a_fenced_layout_section(text: str, expected: str) -> None:
    assert carry_layout_over(text, "BODY\n")[0] == expected


def test_carry_over_refuses_text_without_the_architecture_fence() -> None:
    with pytest.raises(MarkerError, match="no kickstart fence"):
        carry_layout_over("# Hand-written notes\n", "BODY\n")
