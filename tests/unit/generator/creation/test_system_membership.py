"""Placement of a new project relative to the nearest enclosing system root."""

import json
from pathlib import Path

import pytest

from src.generator.manifest.scaffold_contract import MANIFEST_PATH, ScaffoldArtifacts, ScaffoldContract
from src.generator.system_membership import LEGACY_SYSTEM_VALIDATION, place_project, system_placement
from src.generator.planning.template_plan import TemplatePlan
from src.stack.types import TemplateConfig
from src.utils.errors import UnsupportedOptionError


def _write_system(
    root: Path, name: str = "platform", globs: list[str] | None = None, validation: str | None = None
) -> None:
    contract = ScaffoldContract(
        project_kind="system",
        execution_models=("container",),
        runtime_platforms=("local",),
        artifacts=ScaffoldArtifacts(local="compose", ci="github-actions"),
        repo_layout="monorepo",
    )
    manifest = json.loads(contract.manifest_json(name))
    if globs is not None:
        manifest["composition"]["child_manifest_globs"] = globs
    if validation is not None:
        manifest["composition"]["validation"] = validation
    (root / ".kickstart").mkdir(parents=True)
    (root / MANIFEST_PATH).write_text(json.dumps(manifest))


@pytest.mark.parametrize("slot", ["apps", "services", "libs", "tools"])
def test_project_in_a_component_slot_is_a_member(tmp_path: Path, slot: str) -> None:
    _write_system(tmp_path)

    placement = system_placement(tmp_path / slot / "api", "service")

    assert placement.member
    assert placement.system is not None and placement.system.name == "platform"
    assert placement.notice is not None and f"member of system 'platform' at {slot}/api" in placement.notice


def test_project_without_an_enclosing_system_is_standalone(tmp_path: Path) -> None:
    placement = system_placement(tmp_path / "services" / "api", "service")

    assert placement.system is None and not placement.member and placement.notice is None


@pytest.mark.parametrize("relative", ["packages/api", "api", "services/api/libs/core"])
def test_project_outside_the_slots_stays_standalone_with_a_notice(tmp_path: Path, relative: str) -> None:
    _write_system(tmp_path)

    placement = system_placement(tmp_path / relative, "library")

    assert not placement.member
    assert placement.notice is not None and "not in one of its component slots" in placement.notice
    assert "apps/*, services/*, libs/*, tools/*" in placement.notice


def test_system_inside_a_slot_stays_standalone(tmp_path: Path) -> None:
    _write_system(tmp_path)

    placement = system_placement(tmp_path / "services" / "inner", "system")

    assert not placement.member
    assert placement.notice is not None and "Systems are not wired into another system" in placement.notice


def test_the_nearest_system_decides_and_other_manifests_are_passed_over(tmp_path: Path) -> None:
    _write_system(tmp_path, "outer")
    inner = tmp_path / "systems" / "inner"
    _write_system(inner, "inner")
    leaf = inner / "services" / "api"
    (leaf / ".kickstart").mkdir(parents=True)
    (leaf / MANIFEST_PATH).write_text(json.dumps({"project": {"kind": "service"}}))
    broken = inner / "tools" / "broken"
    (broken / ".kickstart").mkdir(parents=True)
    (broken / MANIFEST_PATH).write_text("{not json")

    web = system_placement(inner / "apps" / "web", "frontend")
    assert web.member and web.system is not None and web.system.name == "inner"
    nested_in_leaf = system_placement(leaf / "libs" / "core", "library")
    assert nested_in_leaf.system is not None and nested_in_leaf.system.name == "inner"
    assert not nested_in_leaf.member
    below_broken = system_placement(broken / "x", "library")
    assert below_broken.system is not None and below_broken.system.name == "inner"


def test_recorded_child_globs_decide_membership(tmp_path: Path) -> None:
    _write_system(tmp_path, globs=["components/*/.kickstart/scaffold.json"])

    assert system_placement(tmp_path / "components" / "api", "service").member
    assert not system_placement(tmp_path / "services" / "api", "service").member


def test_member_placement_rewrites_layout_and_drops_repository_root_files(tmp_path: Path) -> None:
    _write_system(tmp_path)
    plan = TemplatePlan.from_templates(
        [
            TemplateConfig("Makefile", "python/Makefile.tpl"),
            TemplateConfig(".github/workflows/ci.yml", "_shared/github/ci-python.yml.tpl"),
            TemplateConfig(".github/dependabot.yml", "_shared/github/dependabot.yml.tpl"),
        ],
        {"shared": "value"},
    )
    contract = ScaffoldContract(project_kind="library", execution_models=("library",), runtime_platforms=("none",))

    member = system_placement(tmp_path / "libs" / "core", "library")
    standalone = system_placement(tmp_path / "other" / "core", "library")

    assert [entry.target for entry in member.template_plan(plan).entries()] == ["Makefile"]
    assert member.template_plan(plan).base_vars == {"shared": "value"}
    assert member.contract(contract).repo_layout == "system-member"
    assert standalone.template_plan(plan) is plan
    assert standalone.contract(contract) is contract


def test_place_project_refuses_gh_for_a_member_only(tmp_path: Path) -> None:
    _write_system(tmp_path)

    with pytest.raises(
        UnsupportedOptionError, match="--gh does not apply to a project created inside system 'platform'"
    ):
        place_project(tmp_path / "services" / "api", "service", gh=True)
    assert not place_project(tmp_path / "packages" / "api", "service", gh=True).member
    assert not place_project(tmp_path / "services" / "inner", "system", gh=True).member


def test_a_system_that_predates_member_wiring_keeps_slot_projects_standalone(tmp_path: Path) -> None:
    _write_system(tmp_path, validation=LEGACY_SYSTEM_VALIDATION)

    placement = system_placement(tmp_path / "services" / "api", "service")

    assert not placement.member
    assert placement.notice is not None and "validates scaffold files only" in placement.notice
    assert "standalone project with its own CI" in placement.notice


def test_unreadable_ancestor_directories_are_passed_over(tmp_path: Path) -> None:
    _write_system(tmp_path)
    locked = tmp_path / "services" / "locked"
    locked.mkdir(parents=True)
    locked.chmod(0o000)
    try:
        placement = system_placement(locked / "inner" / "api", "service")
    finally:
        locked.chmod(0o755)

    assert placement.system is not None and placement.system.name == "platform"
    assert not placement.member
