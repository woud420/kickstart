"""Read-only docs plan: per-scenario statuses and manifest round-trips."""

import json
from dataclasses import replace
from pathlib import Path
import re
from typing import get_args

import pytest

from src.generator.inspection.docs_plan import DocsPlanTargetError, PlanStatus, inspect_docs
from src.generator.planning.layouts import render_architecture_layout, service_directories
from src.generator.manifest.managed_artifacts import ALL_MANAGED_DOCS
from src.generator.managed_docs.markers import begin_marker
from src.generator.managed_docs.projections import (
    PROFILE_DEFAULT,
    PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER,
    ProjectionProfile,
    architecture_readme_projection,
    managed_docs_projections,
    scaffold_docs_projections,
)
from src.generator.manifest.scaffold_contract import ScaffoldArtifacts, ScaffoldContract
from src.utils.errors import ManifestShapeError

REPO_ROOT = Path(__file__).resolve().parents[4]


def _service_contract() -> ScaffoldContract:
    return ScaffoldContract(
        schema_version="3.2",
        project_kind="service",
        execution_models=("container",),
        runtime_platforms=("local",),
        artifacts=ScaffoldArtifacts(image="dockerfile"),
    )


def _cli_contract() -> ScaffoldContract:
    return ScaffoldContract(
        schema_version="3.2",
        project_kind="cli",
        execution_models=("cli",),
        runtime_platforms=("local",),
        architecture="modular-cli",
        cli_framework="typer",
        command_root="src/cli/commands",
        entrypoint="src/main.py",
        operation_root="src/operations",
        src_root_files=("main.py",),
    )


def _worker_contract() -> ScaffoldContract:
    return ScaffoldContract(
        schema_version="3.2",
        project_kind="worker",
        execution_models=("cloudflare-worker",),
        runtime_platforms=("cloudflare-workers",),
        artifacts=ScaffoldArtifacts(worker="wrangler"),
        provider_targets=("cloudflare",),
    )


def _system_contract() -> ScaffoldContract:
    return ScaffoldContract(
        schema_version="3.2",
        project_kind="system",
        execution_models=("container",),
        runtime_platforms=("kubernetes",),
        artifacts=ScaffoldArtifacts(iac="terraform"),
        repo_layout="monorepo",
        workspace_tooling="bun-turbo",
        knowledge_adapter="backstage",
    )


def _write_repo(root: Path, contract: ScaffoldContract, profile: ProjectionProfile = PROFILE_DEFAULT) -> None:
    (root / ".kickstart").mkdir(parents=True, exist_ok=True)
    (root / ".kickstart" / "scaffold.json").write_text(contract.manifest_json("planned"), encoding="utf-8")
    for projection in managed_docs_projections(contract, "planned", profile):
        path = root / projection.target
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(projection.content, encoding="utf-8")


def _architecture(root: Path) -> Path:
    return root / "docs" / "architecture" / "README.md"


def test_fresh_scaffold_is_in_sync(tmp_path: Path) -> None:
    _write_repo(tmp_path, _service_contract())

    report = inspect_docs(tmp_path)

    assert report.in_sync
    statuses = {entry.artifact_id: entry.status for entry in report.entries}
    assert statuses["agent-map"] == "in-sync"
    assert statuses["architecture-readme"] == "in-sync"


def test_edit_inside_fence_is_content_drift_with_diff(tmp_path: Path) -> None:
    _write_repo(tmp_path, _service_contract())
    agents = tmp_path / "AGENTS.md"
    agents.write_text(
        agents.read_text(encoding="utf-8").replace("orientation surface", "renamed surface"),
        encoding="utf-8",
    )

    report = inspect_docs(tmp_path)

    entry = next(entry for entry in report.entries if entry.artifact_id == "agent-map")
    assert not report.in_sync
    assert entry.status == "content-drift"
    assert "-" in entry.diff and "renamed surface" in entry.diff


def test_unfenced_file_is_a_structural_fact(tmp_path: Path) -> None:
    _write_repo(tmp_path, _service_contract())
    (tmp_path / "AGENTS.md").write_text("# Agent Map\n\nhand-written\n", encoding="utf-8")

    report = inspect_docs(tmp_path)

    entry = next(entry for entry in report.entries if entry.artifact_id == "agent-map")
    assert entry.status == "unfenced"
    assert entry.diff == ""


def test_missing_managed_file_is_would_create(tmp_path: Path) -> None:
    _write_repo(tmp_path, _service_contract())
    (tmp_path / "docs" / "contracts" / "README.md").unlink()

    report = inspect_docs(tmp_path)

    entry = next(entry for entry in report.entries if entry.artifact_id == "contracts-readme")
    assert entry.status == "would-create"


def test_malformed_markers_fail_closed(tmp_path: Path) -> None:
    _write_repo(tmp_path, _service_contract())
    agents = tmp_path / "AGENTS.md"
    agents.write_text(agents.read_text(encoding="utf-8") + begin_marker("agent-map") + "\n", encoding="utf-8")

    report = inspect_docs(tmp_path)

    entry = next(entry for entry in report.entries if entry.artifact_id == "agent-map")
    assert entry.status == "malformed-markers"


@pytest.mark.parametrize("schema_version", ["3.0", "3.1", "3.2", "4.0"])
def test_architecture_fence_is_compared_from_every_supported_schema(tmp_path: Path, schema_version: str) -> None:
    contract = replace(_service_contract(), schema_version=schema_version, language="python", framework="minimal")
    _write_repo(tmp_path, contract)
    architecture = _architecture(tmp_path)
    architecture.write_text(
        architecture.read_text(encoding="utf-8").replace("Architecture Notes", "Hand-edited Notes"), encoding="utf-8"
    )

    entry = next(entry for entry in inspect_docs(tmp_path).entries if entry.artifact_id == "architecture-readme")

    assert entry.status == "content-drift"
    assert "-# planned Architecture Notes" in entry.diff and "+# planned Hand-edited Notes" in entry.diff


def test_project_owned_layout_below_the_fence_is_never_compared(tmp_path: Path) -> None:
    _write_repo(tmp_path, _service_contract())
    architecture = _architecture(tmp_path)
    seeded = architecture.read_text(encoding="utf-8") + "\n" + render_architecture_layout(service_directories())
    architecture.write_text(seeded.replace("- `src/routes/` — HTTP surface: one module per route group\n", ""))

    report = inspect_docs(tmp_path)

    assert report.in_sync


def test_pre_change_layout_inside_the_fence_is_content_drift_until_moved_out(tmp_path: Path) -> None:
    """A README generated before the layout list left the fence drifts until the list sits below it."""
    contract = _service_contract()
    _write_repo(tmp_path, contract)
    body = architecture_readme_projection(contract, "planned").body
    layout = "## Layout\n\n- `src/` — application source\n"
    intro_end = body.index("## Start Here")
    legacy = f"{begin_marker('architecture-readme')}\n{body[:intro_end]}{layout}\n{body[intro_end:]}"
    legacy += "<!-- kickstart:end architecture-readme -->\n"
    _architecture(tmp_path).write_text(legacy, encoding="utf-8")

    drifted = next(entry for entry in inspect_docs(tmp_path).entries if entry.artifact_id == "architecture-readme")
    assert drifted.status == "content-drift"
    assert "+## Layout" in drifted.diff and "+- `src/` — application source" in drifted.diff

    moved = legacy.replace(f"{layout}\n", "") + "\n" + layout
    _architecture(tmp_path).write_text(moved, encoding="utf-8")

    assert inspect_docs(tmp_path).in_sync


def test_manifest_without_project_name_is_a_target_error(tmp_path: Path) -> None:
    _write_repo(tmp_path, _service_contract())
    manifest_path = tmp_path / ".kickstart" / "scaffold.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    del manifest["project"]["name"]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(DocsPlanTargetError, match="project.name"):
        inspect_docs(tmp_path)


def test_missing_architecture_readme_is_reported(tmp_path: Path) -> None:
    _write_repo(tmp_path, _service_contract())
    (tmp_path / "docs" / "architecture" / "README.md").unlink()

    report = inspect_docs(tmp_path)

    entry = next(entry for entry in report.entries if entry.artifact_id == "architecture-readme")
    assert entry.status == "would-create"
    assert not report.in_sync


def test_unfenced_architecture_readme_is_not_presence_only(tmp_path: Path) -> None:
    _write_repo(tmp_path, _service_contract())
    (tmp_path / "docs" / "architecture" / "README.md").write_text("# hand-written map\n", encoding="utf-8")

    report = inspect_docs(tmp_path)

    entry = next(entry for entry in report.entries if entry.artifact_id == "architecture-readme")
    assert entry.status == "unfenced"
    assert not report.in_sync


def test_malformed_architecture_fence_is_reported(tmp_path: Path) -> None:
    _write_repo(tmp_path, _service_contract())
    (tmp_path / "docs" / "architecture" / "README.md").write_text(
        f"{begin_marker('architecture-readme')}\n# map without an end marker\n", encoding="utf-8"
    )

    report = inspect_docs(tmp_path)

    entry = next(entry for entry in report.entries if entry.artifact_id == "architecture-readme")
    assert entry.status == "malformed-markers"
    assert not report.in_sync


def test_from_manifest_rejects_unsupported_schema_versions(tmp_path: Path) -> None:
    manifest = json.loads(_service_contract().manifest_json("planned"))

    manifest["schema_version"] = "4.0"
    with pytest.raises(ManifestShapeError):
        ScaffoldContract.from_manifest(manifest)

    del manifest["schema_version"]
    with pytest.raises(ManifestShapeError):
        ScaffoldContract.from_manifest(manifest)

    manifest["schema_version"] = "3.1"
    assert ScaffoldContract.from_manifest(manifest).schema_version == "3.1"


def test_worker_repo_matches_either_docs_profile(tmp_path: Path) -> None:
    ts_root = tmp_path / "ts-worker"
    rust_root = tmp_path / "rust-worker"
    ts_root.mkdir()
    rust_root.mkdir()
    _write_repo(ts_root, _worker_contract(), PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER)
    _write_repo(rust_root, _worker_contract(), PROFILE_DEFAULT)

    ts_report = inspect_docs(ts_root)
    rust_report = inspect_docs(rust_root)

    assert ts_report.in_sync
    assert rust_report.in_sync
    ts_agent = next(entry for entry in ts_report.entries if entry.artifact_id == "agent-map")
    rust_agent = next(entry for entry in rust_report.entries if entry.artifact_id == "agent-map")
    assert ts_agent.profile == PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER
    assert rust_agent.profile == PROFILE_DEFAULT


def test_missing_manifest_is_a_target_error(tmp_path: Path) -> None:
    with pytest.raises(DocsPlanTargetError):
        inspect_docs(tmp_path)


def test_invalid_manifest_json_is_a_target_error(tmp_path: Path) -> None:
    (tmp_path / ".kickstart").mkdir(parents=True)
    (tmp_path / ".kickstart" / "scaffold.json").write_text("{not json", encoding="utf-8")

    with pytest.raises(DocsPlanTargetError):
        inspect_docs(tmp_path)


def test_report_json_shape(tmp_path: Path) -> None:
    _write_repo(tmp_path, _service_contract())

    payload = json.loads(inspect_docs(tmp_path).to_json())

    assert payload["in_sync"] is True
    assert {entry["artifact"] for entry in payload["entries"]} == {
        "agent-map",
        "claude-pointer",
        "agents-skills-readme",
        "docs-index",
        "contracts-readme",
        "operations-readme",
        "decisions-readme",
        "ideas-readme",
        "plans-readme",
        "architecture-readme",
    }


def test_manifest_round_trip_reproduces_projections() -> None:
    for contract in (_service_contract(), _cli_contract(), _worker_contract(), _system_contract()):
        manifest = json.loads(contract.manifest_json("planned"))

        rebuilt = ScaffoldContract.from_manifest(manifest)

        assert scaffold_docs_projections(rebuilt) == scaffold_docs_projections(contract)
        if contract.project_kind == "worker":
            assert scaffold_docs_projections(
                rebuilt, PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER
            ) == scaffold_docs_projections(contract, PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER)


def test_from_manifest_rejects_bad_shapes() -> None:
    good = json.loads(_service_contract().manifest_json("planned"))

    no_project = {key: value for key, value in good.items() if key != "project"}
    bad_kind = json.loads(json.dumps(good))
    bad_kind["project"]["kind"] = "spaceship"
    bad_models = json.loads(json.dumps(good))
    bad_models["execution"]["models"] = "container"
    bad_schema = json.loads(json.dumps(good))
    bad_schema["schema_version"] = 4
    bad_knowledge = json.loads(json.dumps(good))
    bad_knowledge["knowledge_adapter"] = {"kind": "backstage"}

    for manifest in (no_project, bad_kind, bad_models, bad_schema, bad_knowledge):
        with pytest.raises(ManifestShapeError):
            ScaffoldContract.from_manifest(manifest)


@pytest.mark.parametrize(
    ("language", "correct", "wrong"),
    [
        ("typescript", PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER, PROFILE_DEFAULT),
        ("rust", PROFILE_DEFAULT, PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER),
    ],
)
def test_known_worker_language_rejects_wrong_docs_profile(
    tmp_path: Path, language: str, correct: ProjectionProfile, wrong: ProjectionProfile
) -> None:
    contract = replace(_worker_contract(), language=language)
    _write_repo(tmp_path, contract, correct)
    assert inspect_docs(tmp_path).in_sync
    wrong_agents = scaffold_docs_projections(contract, wrong)[0]
    (tmp_path / "AGENTS.md").write_text(wrong_agents.content, encoding="utf-8")
    report = inspect_docs(tmp_path)
    assert not report.in_sync
    assert next(entry for entry in report.entries if entry.artifact_id == "agent-map").status == "content-drift"


def test_unknown_worker_language_is_a_target_error(tmp_path: Path) -> None:
    contract = replace(_worker_contract(), language="python")
    _write_repo(tmp_path, contract)
    before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}

    with pytest.raises(DocsPlanTargetError, match="unsupported Worker project.language: 'python'"):
        inspect_docs(tmp_path)

    assert {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()} == before


def test_plan_scope_contract_lists_every_managed_doc_and_every_status() -> None:
    contract = (REPO_ROOT / "docs/contracts/plan-drift-scope.md").read_text(encoding="utf-8")
    covered = contract.split("\n## Covered\n", 1)[1].split("\n## ", 1)[0]
    assert re.findall(r"^- `([^`]+)`$", covered, re.M) == [artifact.target for artifact in ALL_MANAGED_DOCS]
    for status in get_args(PlanStatus):
        assert f"`{status}`" in covered, status
