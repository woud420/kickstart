import pytest

from src.stack.profile import stack_registry
from src.stack.types import TemplateConfig
from src.utils.errors import LanguageNotSupportedError


def test_language_and_runtime_aliases_normalize_to_canonical_ids():
    assert stack_registry.normalize_language("ts") == "typescript"
    assert stack_registry.normalize_language("c++") == "cpp"
    assert stack_registry.normalize_service_runtime("cf-worker") == "cloudflare-workers"
    assert stack_registry.normalize_system_runtime("k8s") == "kubernetes"
    assert stack_registry.normalize_cloud("cf") == "cloudflare"
    assert stack_registry.normalize_workspace_tooling("turbo") == "bun-turbo"


def test_container_service_selection_includes_templates_and_smoke_commands():
    selection = stack_registry.service_selection("typescript", "container")

    assert selection.language == "typescript"
    assert selection.runtime == "container"
    assert selection.artifact_tool == "docker"
    assert "make check" in selection.smoke_commands
    assert {"target": "package.json", "template": "typescript/package.json.tpl"} in selection.template_configs()
    assert TemplateConfig("bunfig.toml", "typescript/bunfig.toml.tpl") in selection.templates


def test_cloudflare_worker_service_selection_is_language_limited():
    selection = stack_registry.service_selection("rust", "cloudflare-workers")

    assert selection.artifact_tool == "wrangler"
    assert "make check" in selection.smoke_commands
    assert {"target": "src/lib.rs", "template": "cloudflare-workers/rust/src/lib.rs.tpl"} in selection.template_configs()

    with pytest.raises(LanguageNotSupportedError):
        stack_registry.service_selection("cpp", "cloudflare-workers")


def test_cloudflare_worker_service_selection_rejects_helm():
    with pytest.raises(ValueError, match="does not support Helm"):
        stack_registry.service_selection("typescript", "cloudflare-workers", helm=True)


def test_system_selection_resolves_cloud_knowledge_runtime_and_templates():
    selection = stack_registry.system_selection(
        cloud="multi",
        knowledge="both",
        runtime="cloudflare-workers",
        workspace_tooling="bun-turbo",
    )

    assert selection.clouds == ("aws", "gcp", "cloudflare")
    assert selection.cloud_label == "AWS, GCP, CLOUDFLARE"
    assert selection.include_backstage is True
    assert selection.include_obsidian is True
    assert selection.uses_kubernetes is False
    assert selection.uses_cloudflare_workers is True
    assert selection.workspace_tooling == "bun-turbo"
    assert selection.uses_bun_turbo is True
    assert selection.artifact_label == "Wrangler"
    assert "make cf-worker-notes" in selection.smoke_commands

    template_pairs = {(template.target, template.template) for template in selection.templates}
    assert ("infra/cloudflare/workers/README.md", "cloudflare_workers_readme.md") in template_pairs
    assert ("catalog-info.yaml", "catalog-info.yaml") in template_pairs
    assert (".obsidian/app.json", "obsidian_app.json") in template_pairs
    assert ("package.json", "package.json.tpl") in template_pairs


def test_system_selection_is_workspace_neutral_by_default():
    selection = stack_registry.system_selection(cloud="aws", runtime="kubernetes")

    assert selection.workspace_tooling == "none"
    assert selection.workspace_tooling_label == "None"
    assert selection.uses_bun_turbo is False

    template_pairs = {(template.target, template.template) for template in selection.templates}
    assert ("package.json", "package.json.tpl") not in template_pairs
    assert ("turbo.json", "turbo.json.tpl") not in template_pairs
    assert ("config/tsconfig/base.json", "tsconfig_base.json.tpl") not in template_pairs


def test_system_selection_can_emit_bun_turbo_workspace_tooling():
    selection = stack_registry.system_selection(workspace_tooling="bun-turbo")

    assert selection.workspace_tooling == "bun-turbo"
    assert selection.workspace_tooling_label == "Bun + Turbo"
    assert selection.uses_bun_turbo is True

    template_pairs = {(template.target, template.template) for template in selection.templates}
    assert ("package.json", "package.json.tpl") in template_pairs
    assert ("turbo.json", "turbo.json.tpl") in template_pairs
    assert ("config/tsconfig/base.json", "tsconfig_base.json.tpl") in template_pairs


def test_hybrid_system_selection_reports_both_artifact_tools():
    selection = stack_registry.system_selection(runtime="hybrid")

    assert selection.uses_kubernetes is True
    assert selection.uses_cloudflare_workers is True
    assert selection.artifact_tool == "kustomize+wrangler"
    assert selection.artifact_label == "Kustomize and Wrangler"
    assert "make k8s-render ENV=dev" in selection.smoke_commands
    assert "make cf-worker-notes" in selection.smoke_commands


@pytest.mark.parametrize("alias", ["local", "compose", "docker-compose", "local-only"])
def test_local_system_runtime_aliases_normalize_to_local(alias: str):
    assert stack_registry.normalize_system_runtime(alias) == "local"


@pytest.mark.parametrize("cloud", ["multi", "none", "local"])
def test_local_system_selection_has_no_deployment_templates_or_provider_targets(cloud: str):
    selection = stack_registry.system_selection(cloud=cloud, runtime="local")

    assert selection.local_only is True
    assert selection.uses_kubernetes is False
    assert selection.uses_cloudflare_workers is False
    assert selection.cloud == "none"
    assert selection.clouds == ()
    assert (selection.artifact_tool, selection.artifact_label) == ("compose", "Compose")
    assert selection.smoke_commands == ("make install", "make test", "make check")

    targets = {template.target for template in selection.templates}
    assert "infra/docker/docker-compose.yml" in targets
    assert {".github/workflows/build.yml", ".github/workflows/test.yml"} <= targets
    assert ".github/workflows/deploy.yml" not in targets
    assert not any(target.startswith("infra/terraform/") for target in targets)


@pytest.mark.parametrize("cloud", ["aws", "gcp", "cloudflare"])
def test_local_system_selection_rejects_provider_targets(cloud: str):
    with pytest.raises(ValueError, match=f"has no provider targets; remove --cloud {cloud}"):
        stack_registry.system_selection(cloud=cloud, runtime="local")


def test_local_system_selection_rejects_helm():
    with pytest.raises(ValueError, match="does not generate Kubernetes artifacts; remove --helm"):
        stack_registry.system_selection(cloud="none", runtime="local", helm=True)


@pytest.mark.parametrize("runtime", ["kubernetes", "cloudflare-workers", "hybrid"])
def test_deployment_system_runtimes_keep_terraform_and_deploy_workflow(runtime: str):
    selection = stack_registry.system_selection(cloud="none", runtime=runtime)

    targets = {template.target for template in selection.templates}
    assert selection.local_only is False
    assert ".github/workflows/deploy.yml" in targets
    assert "infra/terraform/env/dev/main.tf" in targets
