"""Public API for kickstart generators."""

from src.generator.frontend import FrontendGenerator
from src.generator.lib import CLIGenerator, LibraryGenerator
from src.generator.service import ServiceGenerator
from src.generator.system import SystemGenerator
from src.utils.types import GeneratorConfig

__all__ = [
    "create_service",
    "create_frontend",
    "create_lib",
    "create_cli",
    "create_system",
]


def create_service(name: str, lang: str, gh: bool, config: GeneratorConfig, *, helm: bool = False, root: str | None = None,
                  database: str | None = None, cache: str | None = None, auth: str | None = None,
                  framework: str | None = None, runtime: str = "container", example: bool = False,
                  route_policy_origin: str | None = None) -> None:
    """Create a backend service project.

    Args:
        name: Service name
        lang: Programming language
        gh: Create GitHub repository
        config: Configuration dictionary
        helm: Include Helm charts
        root: Root directory
        database: Database extension (postgres: Python/FastAPI and TypeScript containers; sqlite: Python/FastAPI, Rust, and TypeScript containers; mysql: Python/FastAPI, Rust, and TypeScript containers)
        cache: Cache extension (implemented: redis for Python/FastAPI and Rust container services)
        auth: Authentication extension (implemented: jwt for Python/FastAPI, Rust, and TypeScript container services)
        framework: HTTP framework (None for FastAPI default, minimal for standard library)
        runtime: Service execution profile (container or cloudflare-workers)
        example: Add sample users code (Python FastAPI container services only)
        route_policy_origin: HTTPS origin for the optional route declaration and offline checks.
    """
    generator = ServiceGenerator(
        name,
        lang,
        gh,
        config,
        helm=helm,
        root=root,
        database=database,
        cache=cache,
        auth=auth,
        framework=framework,
        runtime=runtime,
        example=example,
        route_policy_origin=route_policy_origin,
    )
    generator.create()


def create_frontend(name: str, gh: bool, config: GeneratorConfig, *, root: str | None = None) -> None:
    """Create a frontend application."""
    generator = FrontendGenerator(name, gh, config, root)
    generator.create()


def create_lib(name: str, lang: str, gh: bool, config: GeneratorConfig, *, root: str | None = None) -> None:
    """Create a library project."""
    generator = LibraryGenerator(name, lang, gh, config, root)
    generator.create()


def create_cli(name: str, lang: str, gh: bool, config: GeneratorConfig, *, root: str | None = None) -> None:
    """Create a CLI application."""
    generator = CLIGenerator(name, lang, gh, config, root)
    generator.create()


def create_system(
    name: str,
    gh: bool,
    config: GeneratorConfig,
    *,
    helm: bool = False,
    root: str | None = None,
    cloud: str = "multi",
    knowledge: str = "none",
    runtime: str = "kubernetes",
    workspace_tooling: str = "none",
) -> None:
    """Create a system scaffold."""
    generator = SystemGenerator(
        name,
        gh,
        config,
        helm=helm,
        root=root,
        cloud=cloud,
        knowledge=knowledge,
        runtime=runtime,
        workspace_tooling=workspace_tooling,
    )
    generator.create()
