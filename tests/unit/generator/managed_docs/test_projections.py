"""The managed docs projection registry: pure, enumerable, deterministic."""

import json
from dataclasses import replace
import re

import pytest

from src.generator.planning.layouts import scaffold_contract_directories
from src.generator.manifest.managed_artifacts import ALL_MANAGED_DOCS
from src.generator.managed_docs.markers import fence, find_fenced_region
from src.generator.managed_docs.projections import (
    PROFILE_DEFAULT,
    PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER,
    agent_map_content,
    architecture_readme_content,
    architecture_readme_projection,
    architecture_title,
    contracts_content,
    docs_index_content,
    managed_docs_projections,
    operations_content,
    scaffold_docs_projections,
)
from src.generator.manifest.scaffold_contract import (
    ScaffoldArtifacts,
    ScaffoldContract,
    ScaffoldLifecycle,
    ScaffoldServiceExtensions,
    manifest_project_name,
)


def _service_contract() -> ScaffoldContract:
    return ScaffoldContract(
        project_kind="service",
        execution_models=("container",),
        runtime_platforms=("local",),
        artifacts=ScaffoldArtifacts(image="dockerfile"),
    )


def _cli_contract() -> ScaffoldContract:
    return ScaffoldContract(
        project_kind="cli",
        execution_models=("cli",),
        runtime_platforms=("local",),
        architecture="modular-cli",
        cli_framework="typer",
        command_root="src/cli/commands",
        entrypoint="src/main.py",
        operation_root="src/operations",
    )


def _worker_contract() -> ScaffoldContract:
    return ScaffoldContract(
        project_kind="worker",
        execution_models=("cloudflare-worker",),
        runtime_platforms=("cloudflare-workers",),
        artifacts=ScaffoldArtifacts(worker="wrangler"),
        provider_targets=("cloudflare",),
    )


def test_registry_ids_and_targets_are_stable() -> None:
    projections = scaffold_docs_projections(_service_contract())

    assert [projection.id for projection in projections] == [
        "agent-map",
        "claude-pointer",
        "agents-skills-readme",
        "docs-index",
        "contracts-readme",
        "operations-readme",
        "decisions-readme",
        "ideas-readme",
        "plans-readme",
    ]
    assert [projection.target for projection in projections] == [
        "AGENTS.md",
        "CLAUDE.md",
        ".agents/skills/README.md",
        "docs/README.md",
        "docs/contracts/README.md",
        "docs/operations/README.md",
        "docs/decisions/README.md",
        "docs/ideas/README.md",
        "docs/plans/README.md",
    ]


def test_docs_index_links_every_generated_docs_category_in_layout_order() -> None:
    linked = re.findall(r"\]\(([a-z]+)/README\.md\)", docs_index_content())
    generated = [directory.removeprefix("docs/") for directory in scaffold_contract_directories()
                 if directory.startswith("docs/")]
    assert linked == generated


def test_renders_are_deterministic_across_kinds_and_profiles() -> None:
    cases = (
        (_service_contract(), PROFILE_DEFAULT),
        (_cli_contract(), PROFILE_DEFAULT),
        (_worker_contract(), PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER),
    )
    for contract, profile in cases:
        first = scaffold_docs_projections(contract, profile)
        second = scaffold_docs_projections(contract, profile)
        assert first == second, f"non-deterministic render for {contract.project_kind}/{profile}"


def test_default_agent_map_is_orientation_first() -> None:
    content = agent_map_content(_service_contract())

    assert "docs/architecture/" in content
    assert "orientation surface" in content
    assert "before changing generated conventions" not in content


def test_worker_profile_variants_are_contract_gated() -> None:
    worker = _worker_contract()
    service = _service_contract()
    profile = PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER

    assert "Do not hand-edit generated contract files" in agent_map_content(worker, profile)
    assert "Scaffold identity" in contracts_content(worker, profile)
    assert "Lifecycle flow" in operations_content(worker, profile)
    assert "Scaffold identity" not in contracts_content(service, profile)
    assert "Lifecycle flow" not in operations_content(service, profile)


def test_cli_contract_renders_framework_boundaries() -> None:
    content = contracts_content(_cli_contract())

    assert "`typer`" in content
    assert "`src/cli/commands`" in content
    assert "`src/operations`" in content
    assert "`src/main.py`" in content


def _system_contract() -> ScaffoldContract:
    return ScaffoldContract(
        project_kind="system",
        execution_models=("container",),
        runtime_platforms=("kubernetes",),
        repo_layout="monorepo",
    )


def test_architecture_projection_is_a_fenced_render_of_contract_and_name() -> None:
    contract = _service_contract()

    projection = architecture_readme_projection(contract, "api")

    assert projection.id == "architecture-readme"
    assert projection.target == "docs/architecture/README.md"
    assert projection.body == architecture_readme_content(contract, "api")
    assert projection.content == fence("architecture-readme", projection.body)
    assert "## Layout" not in projection.body


@pytest.mark.parametrize(
    ("contract", "title"),
    [
        (_service_contract(), "demo Architecture Notes"),
        (_worker_contract(), "demo Cloudflare Worker Architecture Notes"),
        (
            ScaffoldContract(project_kind="service", execution_models=("cloudflare-worker",), runtime_platforms=()),
            "demo Cloudflare Worker Architecture Notes",
        ),
        (ScaffoldContract(project_kind="frontend", execution_models=(), runtime_platforms=()), "demo Frontend Docs"),
        (ScaffoldContract(project_kind="library", execution_models=(), runtime_platforms=()), "demo Library Docs"),
        (_cli_contract(), "demo CLI Docs"),
        (_system_contract(), "demo System Docs"),
    ],
)
def test_architecture_title_reproduces_each_kinds_title(contract: ScaffoldContract, title: str) -> None:
    assert architecture_title(contract, "demo") == title
    assert architecture_readme_content(contract, "demo").startswith(f"# {title}\n")


def test_architecture_entrypoint_line_is_true_for_each_kind() -> None:
    assert "- Entrypoint: `src/main.py`\n" in architecture_readme_content(_cli_contract(), "demo")
    assert "- Entrypoint: see `src/`\n" in architecture_readme_content(_service_contract(), "demo")
    system = architecture_readme_content(_system_contract(), "demo")
    assert "`src/`" not in system
    assert "- Entrypoint: none at the system root." in system
    assert "`composition.component_slots` in `.kickstart/scaffold.json`" in system


def test_architecture_capabilities_come_from_recorded_extensions() -> None:
    contract = ScaffoldContract(
        project_kind="service",
        execution_models=("container",),
        runtime_platforms=("local",),
        service_extensions=ScaffoldServiceExtensions(database="postgres", auth="jwt"),
    )

    body = architecture_readme_content(contract, "api")

    assert "## Selected Capabilities\n\n- auth: `jwt`" in body
    assert "- database: `postgres`" in body
    assert "## Selected Capabilities" not in architecture_readme_content(_service_contract(), "api")


def test_every_managed_doc_re_renders_from_the_manifest_alone() -> None:
    contracts = (
        replace(_service_contract(), language="python", framework="minimal"),
        replace(_cli_contract(), language="python", framework="typer"),
        replace(_worker_contract(), project_kind="service", language="typescript"),
        _system_contract(),
    )
    for contract in contracts:
        manifest = json.loads(contract.manifest_json("demo"))

        rebuilt = ScaffoldContract.from_manifest(manifest)
        projections = managed_docs_projections(rebuilt, manifest_project_name(manifest))

        assert [projection.id for projection in projections] == [artifact.id for artifact in ALL_MANAGED_DOCS]
        assert [projection.target for projection in projections] == [artifact.target for artifact in ALL_MANAGED_DOCS]
        assert projections == managed_docs_projections(contract, "demo")


def test_projection_contents_are_single_owned_regions() -> None:
    projections = scaffold_docs_projections(_service_contract())

    for projection in projections:
        region = find_fenced_region(projection.content, projection.id)
        assert region is not None, f"{projection.id} content is not fenced"
        assert projection.content == fence(projection.id, projection.body)
        assert region.inner == projection.body
    assert projections[0].body == agent_map_content(_service_contract())


def test_worker_agent_map_derives_commands_from_contract_lifecycle() -> None:
    contract = ScaffoldContract(
        project_kind="worker",
        execution_models=("cloudflare-worker",),
        runtime_platforms=("cloudflare-workers",),
        artifacts=ScaffoldArtifacts(worker="wrangler"),
        provider_targets=("cloudflare",),
        lifecycle=ScaffoldLifecycle(
            install="npm ci",
            test="npm test",
            check="npm run verify",
            dev="npm run dev",
            deploy="npm run deploy",
        ),
    )

    content = agent_map_content(contract, PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER)

    assert "`npm run verify`" in content
    assert "`npm ci`" in content
    assert "before `npm run deploy`" in content
    assert "make check" not in content


def test_system_member_operations_point_at_the_system_root_ci() -> None:
    from dataclasses import replace

    for contract in (_service_contract(), _cli_contract()):
        standalone = operations_content(contract)
        member = operations_content(replace(contract, repo_layout="system-member"))
        assert ".github/workflows/ci.yml" in standalone
        assert ".github/workflows/ci.yml" not in member
        assert "enclosing system root's" in member
