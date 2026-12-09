"""CLI bodies of the read-only inspection verbs: plan, adopt tiers, export.

The integration suite runs these through the installed binary (a separate
process coverage cannot see); these tests drive the same command functions
in-process so the human/json output branches and exit codes stay covered.
"""

import json
from pathlib import Path

import pytest
from rich.console import Console
from typer.testing import CliRunner

from src.cli.main import app
from src.generator.managed_docs.markers import fence
from src.generator.managed_docs.projections import architecture_readme_projection, scaffold_docs_projections
from src.generator.manifest.scaffold_contract import MANIFEST_PATH, ScaffoldArtifacts, ScaffoldContract


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


def _service_contract() -> ScaffoldContract:
    return ScaffoldContract(
        project_kind="service",
        language="python",
        framework="minimal",
        execution_models=("container",),
        runtime_platforms=("local",),
        artifacts=ScaffoldArtifacts(image="dockerfile"),
    )


def _managed_repo(root: Path) -> None:
    """A repo whose managed docs match the current standard byte-for-byte."""
    contract = _service_contract()
    (root / ".kickstart").mkdir(parents=True, exist_ok=True)
    (root / MANIFEST_PATH).write_text(contract.manifest_json("planned"), encoding="utf-8")
    for projection in scaffold_docs_projections(contract):
        target = root / projection.target
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(projection.content, encoding="utf-8")
    architecture = architecture_readme_projection(contract, "planned")
    (root / architecture.target).parent.mkdir(parents=True, exist_ok=True)
    (root / architecture.target).write_text(architecture.content, encoding="utf-8")


def _conformant_repo(root: Path) -> None:
    """A Level 1 repo: the vendor-neutral artifact set, no manifest."""
    for directory in (
        ".agents/skills",
        "docs/architecture",
        "docs/contracts",
        "docs/operations",
        "docs/decisions",
        "docs/ideas",
        "docs/plans",
        ".github/workflows",
    ):
        (root / directory).mkdir(parents=True)
    (root / "AGENTS.md").write_text("# Agent Map\n", encoding="utf-8")
    (root / "README.md").write_text("# demo\n", encoding="utf-8")
    (root / "Makefile").write_text("check:\n\ttrue\n", encoding="utf-8")
    (root / ".github/workflows/ci.yml").write_text("name: ci\n", encoding="utf-8")


def test_version_flag_prints_and_exits(runner: CliRunner) -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert "kickstart v" in result.stdout


def test_plan_reports_in_sync_repo(runner: CliRunner, tmp_path: Path) -> None:
    _managed_repo(tmp_path)

    result = runner.invoke(app, ["plan", str(tmp_path)])

    assert result.exit_code == 0
    assert "Docs plan for" in result.stdout
    assert "in-sync docs/architecture/README.md" in " ".join(result.stdout.split())
    assert "presence-only" not in result.stdout


def test_plan_json_is_machine_readable(runner: CliRunner, tmp_path: Path) -> None:
    _managed_repo(tmp_path)

    result = runner.invoke(app, ["plan", str(tmp_path), "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["in_sync"] is True
    assert {entry["artifact"] for entry in payload["entries"]} >= {"agent-map", "architecture-readme"}


def test_plan_prints_diff_for_fence_edits(runner: CliRunner, tmp_path: Path) -> None:
    _managed_repo(tmp_path)
    agents = tmp_path / "AGENTS.md"
    agents.write_text(
        agents.read_text(encoding="utf-8").replace("orientation surface", "renamed surface"),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["plan", str(tmp_path)])

    assert result.exit_code == 1
    assert "content-drift" in result.stdout
    assert "renamed surface" in result.stdout


def test_plan_usage_error_without_manifest(runner: CliRunner, tmp_path: Path) -> None:
    result = runner.invoke(app, ["plan", str(tmp_path)])

    assert result.exit_code == 2
    assert "cannot plan against" in result.stdout


def test_adopt_check_reports_levels_for_conformant_repo(runner: CliRunner, tmp_path: Path) -> None:
    _conformant_repo(tmp_path)

    result = runner.invoke(app, ["adopt", str(tmp_path), "--check"])

    assert result.exit_code == 0
    assert "achieved: conformant / claimed: conformant" in result.stdout
    assert "ok" in result.stdout


def test_adopt_check_reports_root_level_spec_and_plan_files(runner: CliRunner, tmp_path: Path) -> None:
    _conformant_repo(tmp_path)
    (tmp_path / "SPEC.md").write_text("# Spec\n", encoding="utf-8")
    (tmp_path / "PLAN-v2.md").write_text("# Plan\n", encoding="utf-8")

    result = runner.invoke(app, ["adopt", str(tmp_path), "--check"])

    assert result.exit_code == 1
    output = " ".join(result.stdout.split())
    assert "achieved: conformant / claimed: conformant" in output
    for name in ("PLAN-v2.md", "SPEC.md"):
        assert f"move {name} (specifications and plans live under docs/, not at the root)" in output


def test_adopt_check_names_gaps(runner: CliRunner, tmp_path: Path) -> None:
    result = runner.invoke(app, ["adopt", str(tmp_path), "--check"])

    assert result.exit_code == 1
    assert "needed" in result.stdout
    assert "missing" in result.stdout


def test_adopt_without_check_needs_a_manifest(runner: CliRunner, tmp_path: Path) -> None:
    result = runner.invoke(app, ["adopt", str(tmp_path)])

    assert result.exit_code == 2
    assert "needs a valid manifest" in " ".join(result.stdout.split())


def test_export_backstage_refuses_unfenced_catalog(runner: CliRunner, tmp_path: Path) -> None:
    _managed_repo(tmp_path)
    (tmp_path / "catalog-info.yaml").write_text("apiVersion: backstage.io/v1alpha1\n", encoding="utf-8")

    result = runner.invoke(app, ["export", "backstage", str(tmp_path)])

    assert result.exit_code == 1
    assert "refusing" in result.stdout


def test_export_backstage_usage_error_without_manifest(runner: CliRunner, tmp_path: Path) -> None:
    result = runner.invoke(app, ["export", "backstage", str(tmp_path)])

    assert result.exit_code == 2
    assert "cannot export" in result.stdout


def test_export_backstage_warns_on_missing_required_lines(runner: CliRunner, tmp_path: Path) -> None:
    _managed_repo(tmp_path)
    (tmp_path / "catalog-info.yaml").write_text(
        fence("catalog-derived", "apiVersion: backstage.io/v1alpha1\n", style="yaml"),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["export", "backstage", str(tmp_path)])

    assert result.exit_code == 1
    assert "warning" in result.stdout


@pytest.mark.parametrize("name", ["missing[/oops]", "missing[red]name"])
@pytest.mark.parametrize("columns", [20, 80])
def test_adopt_reports_literal_invalid_path(
    tmp_path: Path, name: str, columns: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("src.cli.failures.print", Console(width=columns).print)
    result = CliRunner().invoke(app, ["adopt", str(tmp_path / name), "--check"])

    assert result.exit_code == 2
    # Rich can wrap inside the path as well as between diagnostic words.
    assert name in result.stdout.replace("\n", "")
    assert "not an existing directory" in " ".join(result.stdout.split())
