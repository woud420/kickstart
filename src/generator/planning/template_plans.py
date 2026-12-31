"""Reusable template render plans for generators."""

from src.generator.planning.template_plan import TemplatePlan
from src.stack.templates import (
    dependabot_config,
    language_ci_workflow,
    language_package_ecosystems,
    rust_toolchain_template,
    typescript_lint_format_templates,
    typescript_tooling_templates,
)
from src.stack.types import TemplateConfig
from src.utils.types import TemplateVars

# Each CLI's `make dev` runs its sample `check` command through the language Makefile's runner.
_CLI_DEV_COMMANDS = {
    "python": "python -m src.main check",
    "rust": "cargo run -- check",
    "typescript": "run dev",
}
# A library has nothing to run, so its Makefile and README offer no `dev` target.
_LIBRARY_VARS: TemplateVars = {"kind_label": "library", "dev_command": ""}


def frontend_template_plan() -> TemplatePlan:
    return TemplatePlan.from_templates(
        [
            TemplateConfig("index.html", "index.html.tpl"),
            TemplateConfig(".gitignore", "gitignore.tpl"),
            TemplateConfig("Dockerfile", "Dockerfile.tpl"),
            TemplateConfig("Makefile", "Makefile.tpl", {"has_docker": True}),
            TemplateConfig("README.md", "README.md.tpl"),
            TemplateConfig("package.json", "package.json.tpl"),
            TemplateConfig("tsconfig.json", "tsconfig.json.tpl"),
            TemplateConfig("vite.config.ts", "vite.config.ts.tpl"),
            TemplateConfig("src/App.tsx", "src/App.tsx.tpl"),
            TemplateConfig("src/main.tsx", "src/main.tsx.tpl"),
            TemplateConfig("tests/App.test.tsx", "tests/App.test.tsx.tpl"),
            *typescript_lint_format_templates(),
            *language_ci_workflow("typescript"),
            *dependabot_config("bun", docker=True),
        ]
    )


def library_template_plan(language: str) -> TemplatePlan:
    return _package_template_plan(language)


def cli_template_plan(language: str) -> TemplatePlan:
    common = [
        TemplateConfig(".gitignore", f"{language}/gitignore.tpl"),
        TemplateConfig(
            "Makefile",
            f"{language}/Makefile.tpl",
            {"kind_label": "CLI", "dev_command": _CLI_DEV_COMMANDS.get(language, "")},
        ),
        TemplateConfig("README.md", f"cli/{language}/README.md.tpl"),
        *language_ci_workflow(language),
        *dependabot_config(*language_package_ecosystems(language)),
    ]
    language_specific = {
        "python": (
            TemplateConfig("pyproject.toml", "python/pyproject.cli.toml.tpl"),
        ),
        "rust": (
            TemplateConfig("Cargo.toml", "rust/Cargo.cli.toml.tpl"),
            rust_toolchain_template(),
        ),
        "typescript": (
            TemplateConfig("package.json", "cli/typescript/package.json.tpl"),
            TemplateConfig("tsconfig.json", "cli/typescript/tsconfig.json.tpl"),
            TemplateConfig("vitest.config.ts", "cli/typescript/vitest.config.ts.tpl"),
            *typescript_tooling_templates(),
        ),
    }
    return TemplatePlan.from_templates([*common, *language_specific.get(language, ())])


def python_service_core_template_plan(
    framework: str | None, *, example: bool = False, database: str | None = None, route_policy: bool = False
) -> TemplatePlan:
    """Return the core Python service template plan for the selected framework.

    ``example`` adds the sample users code (FastAPI only); ``database`` picks its migration.
    """
    if framework == "minimal":
        return TemplatePlan.from_templates(
            [
                TemplateConfig("src/main.py", "python/extensions/minimal/core/main.py.tpl"),
                TemplateConfig(".env.example", "python/extensions/minimal/core/env.example.tpl"),
            ]
        )

    return TemplatePlan.from_templates(
        [
            TemplateConfig("src/main.py", "python/core/main.py.tpl", {"example": example}),
            *(python_service_example_templates(database) if example else ()),
            TemplateConfig("src/routes/__init__.py", "python/core/routes/__init__.py.tpl", {"example": example}),
            TemplateConfig("src/routes/health.py", "python/core/routes/health.py.tpl"),
            TemplateConfig("src/config/__init__.py", "python/core/config/__init__.py.tpl"),
            TemplateConfig("src/config/settings.py", "python/core/config/settings.py.tpl"),
            TemplateConfig(".env.example", "python/core/env.example.tpl"),
        ],
        base_vars={"route_policy": True} if route_policy else None,
    )


def python_service_example_templates(database: str | None) -> tuple[TemplateConfig, ...]:
    """Return the sample users domain that ``create service --example`` adds.

    The migration follows the database: the generic users schema without one, the
    Postgres users/profiles schema with Postgres. SQLite and MySQL keep their own
    seeds, which their extensions write.
    """
    migrations = {
        None: "python/core/migrations/001_initial.sql.tpl",
        "postgres": "python/extensions/database/migrations.sql.tpl",
    }
    migration = migrations.get(database)
    return (
        TemplateConfig("src/model/__init__.py", "python/core/model/__init__.py.tpl"),
        TemplateConfig("src/model/entities.py", "python/core/model/entities.py.tpl"),
        TemplateConfig("src/model/dto.py", "python/core/model/dto.py.tpl"),
        TemplateConfig("src/model/repository.py", "python/core/model/repository.py.tpl"),
        TemplateConfig("src/api/__init__.py", "python/core/api/__init__.py.tpl"),
        TemplateConfig("src/api/services.py", "python/core/api/services.py.tpl"),
        TemplateConfig("src/routes/users.py", "python/core/routes/users.py.tpl"),
        *((TemplateConfig("migrations/001_initial.sql", migration),) if migration else ()),
    )


def _package_template_plan(language: str) -> TemplatePlan:
    """Return shared package templates for library-like projects."""
    return TemplatePlan.from_templates(
        [
            TemplateConfig(".gitignore", f"{language}/gitignore.tpl"),
            TemplateConfig("Makefile", f"{language}/Makefile.tpl", _LIBRARY_VARS),
            TemplateConfig("README.md", f"{language}/README.md.tpl", _LIBRARY_VARS),
            *language_ci_workflow(language),
            *dependabot_config(*language_package_ecosystems(language)),
        ]
    )
