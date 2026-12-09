"""Dependencies that generated Python services declare in ``pyproject.toml``.

``pyproject.toml`` is the only dependency declaration a generated Python
project has: runtime packages go in the Poetry main group, which is all the
Docker image installs, and test tooling goes in the dev group. The shared
pytest/ruff/mypy dev tools stay in the pyproject templates because libraries
and CLIs use them too; this module holds what varies by framework and
service extension.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from src.utils.types import TemplateVars


class DuplicateDependencyError(ValueError):
    """Raised when one Poetry dependency table would declare a package twice."""


@dataclass(frozen=True)
class PythonDependency:
    """One package requirement in a Poetry dependency table."""

    name: str
    constraint: str
    extras: tuple[str, ...] = ()

    def toml_entry(self) -> str:
        """Render the requirement as a Poetry dependency-table line."""
        if not self.extras:
            return f'{self.name} = "{self.constraint}"'
        extras = ", ".join(f'"{extra}"' for extra in self.extras)
        return f'{self.name} = {{ version = "{self.constraint}", extras = [{extras}] }}'


@dataclass(frozen=True)
class PythonDependencyPlan:
    """Main-group and dev-group packages rendered into one ``pyproject.toml``."""

    main: tuple[PythonDependency, ...] = ()
    dev: tuple[PythonDependency, ...] = ()

    def __post_init__(self) -> None:
        for group in (self.main, self.dev):
            _reject_duplicates(group)

    def template_vars(self) -> TemplateVars:
        """Return the rendered dependency lines the pyproject template inserts."""
        return {
            "main_dependencies": [dependency.toml_entry() for dependency in self.main],
            "dev_dependencies": [dependency.toml_entry() for dependency in self.dev],
        }


FASTAPI_SERVICE_DEPENDENCIES: tuple[PythonDependency, ...] = (
    PythonDependency("fastapi", ">=0.124,<1"),
    PythonDependency("uvicorn", ">=0.38,<1", ("standard",)),
    PythonDependency("pydantic", ">=2.12,<3"),
    PythonDependency("pydantic-settings", ">=2.12,<3"),
    PythonDependency("email-validator", ">=2.3,<3"),
    PythonDependency("httpx", ">=0.28,<1"),
    PythonDependency("python-dotenv", ">=1.2,<2"),
    PythonDependency("structlog", ">=25.5,<26"),
)
# Service pyprojects set ``asyncio_mode = "auto"``, which needs pytest-asyncio.
SERVICE_DEV_DEPENDENCIES: tuple[PythonDependency, ...] = (
    PythonDependency("pytest-asyncio", ">=1.3,<2"),
    PythonDependency("pytest-cov", ">=7,<8"),
)
POSTGRES_DEPENDENCIES: tuple[PythonDependency, ...] = (
    PythonDependency("asyncpg", ">=0.31,<1"),
    PythonDependency("psycopg", ">=3.2,<4", ("binary",)),
)
SQLITE_DEPENDENCIES: tuple[PythonDependency, ...] = (PythonDependency("aiosqlite", ">=0.22.1,<1"),)
# asyncmy needs cryptography for MySQL 8's default caching_sha2_password login but does not declare it.
MYSQL_DEPENDENCIES: tuple[PythonDependency, ...] = (
    PythonDependency("asyncmy", ">=0.3.0,<0.4"),
    PythonDependency("cryptography", ">=46,<52"),
)
REDIS_DEPENDENCIES: tuple[PythonDependency, ...] = (PythonDependency("redis", ">=7,<8", ("hiredis",)),)
# bcrypt directly: passlib is unmaintained and breaks with bcrypt>=4.1.
JWT_DEPENDENCIES: tuple[PythonDependency, ...] = (
    PythonDependency("python-jose", ">=3.5,<4", ("cryptography",)),
    PythonDependency("bcrypt", ">=4.1,<6"),
    PythonDependency("python-multipart", ">=0.0.20,<1"),
)


def python_service_dependency_plan(
    framework: str | None,
    extension_dependencies: Sequence[PythonDependency] = (),
) -> PythonDependencyPlan:
    """Return the dependency plan for a Python service.

    The minimal framework is standard library only, so its main group holds
    nothing beyond Python itself.
    """
    framework_dependencies = () if framework == "minimal" else FASTAPI_SERVICE_DEPENDENCIES
    return PythonDependencyPlan(
        main=(*framework_dependencies, *extension_dependencies),
        dev=SERVICE_DEV_DEPENDENCIES,
    )


def _reject_duplicates(group: Sequence[PythonDependency]) -> None:
    duplicates = sorted(name for name, count in Counter(dependency.name for dependency in group).items() if count > 1)
    if duplicates:
        raise DuplicateDependencyError(f"dependency group declares {', '.join(duplicates)} more than once")
