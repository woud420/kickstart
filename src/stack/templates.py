"""Stack template mapping helpers."""

from src.stack.agent_workflows import agent_workflow_template_configs
from src.stack.types import KnowledgeProfile, RuntimeProfile, TemplateConfig, WorkspaceToolingProfile


def service_templates(language: str, runtime: str) -> tuple[TemplateConfig, ...]:
    """Return service template mappings for a language/runtime pair."""
    if runtime == "cloudflare-workers":
        return _cloudflare_worker_service_templates(language)

    common = (
        TemplateConfig("README.md", f"{language}/README.md.tpl"),
        TemplateConfig(".gitignore", f"{language}/gitignore.tpl"),
        TemplateConfig("Dockerfile", f"{language}/Dockerfile.tpl"),
        TemplateConfig("Makefile", f"{language}/Makefile.tpl", {"has_docker": True}),
        *language_ci_workflow(language),
        *dependabot_config(*language_package_ecosystems(language), docker=True),
    )
    language_specific = {
        # requirements.txt depends on the framework and extensions, so the
        # service generator renders it once from python/core or python/extensions.
        "python": (TemplateConfig("pyproject.toml", "python/pyproject.toml.tpl", {"has_async": True}),),
        "rust": (
            TemplateConfig("Cargo.toml", "rust/Cargo.toml.tpl"),
            rust_toolchain_template(),
        ),
        "go": (TemplateConfig("go.mod", "go/go.mod.tpl"),),
        "typescript": (
            TemplateConfig("package.json", "typescript/package.json.tpl"),
            TemplateConfig("tsconfig.json", "typescript/tsconfig.json.tpl"),
            *typescript_tooling_templates(),
        ),
        "cpp": (TemplateConfig("CMakeLists.txt", "cpp/CMakeLists.txt.tpl"),),
    }
    return common + language_specific.get(language, ())


def system_templates(
    environments: tuple[str, ...],
    knowledge_profile: KnowledgeProfile,
    runtime_profile: RuntimeProfile,
    workspace_profile: WorkspaceToolingProfile,
) -> tuple[TemplateConfig, ...]:
    """Return system template mappings for selected stack profiles."""
    templates = [
        TemplateConfig("infra/docker/docker-compose.yml", "docker-compose.yml"),
        TemplateConfig("data/postgres/schema.sql", "postgres_schema.sql"),
        TemplateConfig("docs/decisions/0001-stack-profile.md", "adr_stack_profile.md"),
        *agent_workflow_template_configs(),
        TemplateConfig("docs/architecture/context.md", "architecture_context.md"),
        TemplateConfig("docs/data/README.md", "data_readme.md"),
        TemplateConfig("docs/knowledge/README.md", "knowledge_readme.md"),
        TemplateConfig("knowledge/README.md", "knowledge_root_readme.md"),
    ]

    if workspace_profile.uses_bun_turbo:
        templates.extend(
            [
                TemplateConfig("package.json", "package.json.tpl"),
                TemplateConfig("turbo.json", "turbo.json.tpl"),
                TemplateConfig("bunfig.toml", "bunfig.toml.tpl"),
                TemplateConfig("config/tsconfig/base.json", "tsconfig_base.json.tpl"),
            ]
        )

    # A local-only system runs with Docker Compose alone: no Terraform and no deploy workflow.
    if not runtime_profile.local_only:
        templates.extend(_terraform_templates(environments))

    templates.extend(
        [
            TemplateConfig(".github/workflows/build.yml", "build.yml"),
            TemplateConfig(".github/workflows/test.yml", "test.yml"),
        ]
    )
    if not runtime_profile.local_only:
        templates.append(TemplateConfig(".github/workflows/deploy.yml", "deploy.yml"))
    templates.append(TemplateConfig(".github/dependabot.yml", "dependabot.yml"))

    if knowledge_profile.include_backstage:
        templates.extend(
            [
                TemplateConfig("catalog-info.yaml", "catalog-info.yaml"),
                TemplateConfig("templates/backstage/template.yaml", "backstage_template.yaml"),
            ]
        )

    if knowledge_profile.include_obsidian:
        templates.extend(
            [
                TemplateConfig(".obsidian/app.json", "obsidian_app.json"),
                TemplateConfig(".obsidian/graph.json", "obsidian_graph.json"),
            ]
        )

    if runtime_profile.uses_cloudflare_workers:
        templates.extend(
            [
                TemplateConfig("infra/cloudflare/workers/README.md", "cloudflare_workers_readme.md"),
                TemplateConfig("infra/cloudflare/workers/wrangler.example.toml", "cloudflare_workers_wrangler.toml"),
            ]
        )

    return tuple(templates)


def _terraform_templates(environments: tuple[str, ...]) -> list[TemplateConfig]:
    """Return the Terraform root module and per-environment entrypoints of a system."""
    templates = [
        TemplateConfig("infra/terraform/versions.tf", "terraform_versions.tf"),
        TemplateConfig("infra/terraform/providers.tf", "terraform_providers.tf"),
        TemplateConfig("infra/terraform/modules/service_runtime/main.tf", "terraform_module_service_runtime.tf"),
    ]
    for env in environments:
        templates.extend(
            [
                TemplateConfig(f"infra/terraform/env/{env}/main.tf", "terraform_env_main.tf", {"environment": env}),
                TemplateConfig(
                    f"infra/terraform/env/{env}/variables.tf",
                    "variables.tf",
                    {"environment": env},
                ),
                TemplateConfig(
                    f"infra/terraform/env/{env}/terraform.tfvars.example",
                    "terraform.tfvars.example",
                    {"environment": env},
                ),
            ]
        )
    return templates


def kustomize_template_configs() -> tuple[TemplateConfig, ...]:
    """Return Kubernetes Kustomize template mappings."""
    return (
        TemplateConfig("infra/k8s/base/kustomization.yaml", "kustomize/kustomization.yaml"),
        TemplateConfig("infra/k8s/base/deployment.yaml", "kustomize/deployment.yaml"),
        TemplateConfig("infra/k8s/base/service.yaml", "kustomize/service.yaml"),
        TemplateConfig("infra/k8s/base/configmap.yaml", "kustomize/configmap.yaml"),
        TemplateConfig("infra/k8s/base/secret.yaml", "kustomize/secret.yaml"),
        TemplateConfig("infra/k8s/base/hpa.yaml", "kustomize/hpa.yaml"),
        TemplateConfig("infra/k8s/base/networkpolicy.yaml", "kustomize/networkpolicy.yaml"),
    )


def helm_template_configs() -> tuple[TemplateConfig, ...]:
    """Return Helm chart template mappings."""
    return (
        TemplateConfig("infra/helm/example-service/Chart.yaml", "helm/Chart.yaml"),
        TemplateConfig("infra/helm/example-service/values.yaml", "helm/values.yaml"),
        TemplateConfig("infra/helm/example-service/templates/deployment.yaml", "helm/deployment.yaml"),
        TemplateConfig("infra/helm/example-service/templates/service.yaml", "helm/service.yaml"),
        TemplateConfig("infra/helm/example-service/templates/configmap.yaml", "helm/configmap.yaml"),
        TemplateConfig("infra/helm/example-service/templates/_helpers.tpl", "helm/_helpers.tpl"),
    )


_CI_WORKFLOW_LANGUAGES = {"python", "rust", "typescript", "go", "cpp"}


def language_ci_workflow(language: str) -> tuple[TemplateConfig, ...]:
    """Return the per-language CI workflow template, if any.

    Each generated project gets a GitHub Actions workflow that invokes
    ``make check`` so the same lint/typecheck/test gate runs locally and in CI.
    """
    if language not in _CI_WORKFLOW_LANGUAGES:
        return ()
    return (
        TemplateConfig(
            ".github/workflows/ci.yml",
            f"_shared/github/ci-{language}.yml.tpl",
        ),
    )


# Dependabot `package-ecosystem` values per scaffold language; C++ (CMake) has none.
_PACKAGE_ECOSYSTEMS: dict[str, tuple[str, ...]] = {
    "python": ("pip",),
    "rust": ("cargo",),
    "typescript": ("bun",),
    "go": ("gomod",),
}


def language_package_ecosystems(language: str) -> tuple[str, ...]:
    """Return the Dependabot package ecosystems for a scaffold language."""
    return _PACKAGE_ECOSYSTEMS.get(language, ())


def dependabot_config(*package_ecosystems: str, docker: bool = False) -> tuple[TemplateConfig, ...]:
    """Return the Dependabot config for a single-project scaffold.

    Every config also updates GitHub Actions, since every scaffold ships a CI
    workflow; ``docker`` adds Dockerfile base-image updates.
    """
    return (
        TemplateConfig(
            ".github/dependabot.yml",
            "_shared/github/dependabot.yml.tpl",
            {"dependabot_package_ecosystems": list(package_ecosystems), "dependabot_docker": docker},
        ),
    )


def typescript_tooling_templates() -> tuple[TemplateConfig, ...]:
    """Return the build, Bun, lint and format templates shared by TypeScript services and CLIs."""
    return (
        TemplateConfig("tsconfig.build.json", "typescript/tsconfig.build.json.tpl"),
        TemplateConfig("bunfig.toml", "typescript/bunfig.toml.tpl"),
        *typescript_lint_format_templates(),
    )


def typescript_lint_format_templates(
    eslint_template: str = "_shared/typescript/eslint.config.mjs.tpl",
) -> tuple[TemplateConfig, ...]:
    """Return the ESLint and Prettier templates every TypeScript scaffold ships."""
    return (
        TemplateConfig("eslint.config.mjs", eslint_template),
        TemplateConfig(".prettierrc.json", "_shared/typescript/prettierrc.json.tpl"),
        TemplateConfig(".prettierignore", "_shared/typescript/prettierignore.tpl"),
    )


def rust_toolchain_template() -> TemplateConfig:
    """Return the rust-toolchain.toml template every Rust scaffold ships."""
    return TemplateConfig("rust-toolchain.toml", "rust/rust-toolchain.toml.tpl")


def _cloudflare_worker_service_templates(language: str) -> tuple[TemplateConfig, ...]:
    base = f"cloudflare-workers/{language}"
    common = (
        TemplateConfig("README.md", f"{base}/README.md.tpl"),
        TemplateConfig(".gitignore", f"{base}/gitignore.tpl"),
        TemplateConfig("Makefile", f"{base}/Makefile.tpl"),
        TemplateConfig("wrangler.toml", f"{base}/wrangler.toml.tpl"),
        TemplateConfig(".dev.vars.example", f"{base}/dev.vars.example.tpl"),
        *language_ci_workflow(language),
    )
    worker_specific = {
        "typescript": (
            TemplateConfig("package.json", f"{base}/package.json.tpl"),
            TemplateConfig("tsconfig.json", f"{base}/tsconfig.json.tpl"),
            TemplateConfig("src/index.ts", f"{base}/src/index.ts.tpl"),
            TemplateConfig("tests/worker.test.ts", f"{base}/tests/worker.test.ts.tpl"),
            *typescript_lint_format_templates(),
            *dependabot_config("bun"),
        ),
        "rust": (
            TemplateConfig("Cargo.toml", f"{base}/Cargo.toml.tpl"),
            rust_toolchain_template(),
            TemplateConfig("package.json", f"{base}/package.json.tpl"),
            TemplateConfig("src/lib.rs", f"{base}/src/lib.rs.tpl"),
            TemplateConfig("tests/README.md", f"{base}/tests/README.md.tpl"),
            # Wrangler tooling lives in package.json and is installed with Bun.
            *dependabot_config("cargo", "bun"),
        ),
    }
    return common + worker_specific[language]
