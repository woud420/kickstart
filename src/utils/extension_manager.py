"""Extension management system using strategy pattern.

This module provides a unified interface for managing service extensions,
eliminating duplication in extension setup patterns across generators.

The ExtensionManager uses a registry pattern to support different extension
types (database, cache, auth) with configuration-driven approach.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from src.stack.python_dependencies import (
    JWT_DEPENDENCIES,
    MYSQL_DEPENDENCIES,
    POSTGRES_DEPENDENCIES,
    REDIS_DEPENDENCIES,
    SQLITE_DEPENDENCIES,
    PythonDependency,
)
from src.stack.types import TemplateConfig
from src.utils.types import TemplateValue


@dataclass(frozen=True)
class ExtensionConfig:
    """Configuration for a specific extension."""

    name: str
    extension_type: str
    templates: tuple[TemplateConfig, ...]
    dependencies: tuple[PythonDependency, ...] = ()
    directories: tuple[str, ...] = ()


class ExtensionWriter(Protocol):
    """Protocol for objects that can write extension files."""

    def replace_template(self, target: str, template_path: str, **vars: TemplateValue) -> bool:
        """Write a template file, replacing one already written."""
        ...

    def create_directories(self, directories: Sequence[str]) -> bool:
        ...


class Extension:
    """Base class for template-backed extensions."""

    def __init__(self, config: ExtensionConfig) -> None:
        self.config = config

    def apply(self, writer: ExtensionWriter) -> None:
        for template in self.config.templates:
            writer.replace_template(template.target, template.template, **template.vars)

        if self.config.directories:
            writer.create_directories(self.config.directories)


class ExtensionManager:
    """Manages service extensions using strategy pattern.

    Provides a unified interface for adding extensions to services,
    eliminating duplication across different extension types.
    """

    def __init__(self) -> None:
        self._extensions: dict[str, dict[str, Extension]] = {}
        self._setup_default_extensions()

    def _setup_default_extensions(self) -> None:
        postgres_config = ExtensionConfig(
            name="postgres",
            extension_type="database",
            templates=(
                TemplateConfig("src/clients/database.py", "python/extensions/database/dao.py.tpl"),
                TemplateConfig("tests/unit/clients/test_database.py", "python/extensions/database/test_postgres_client.py.tpl"),
            ),
            dependencies=POSTGRES_DEPENDENCIES,
        )
        self._register_extension(Extension(postgres_config))
        sqlite_config = ExtensionConfig(
            name="sqlite",
            extension_type="database",
            templates=(
                TemplateConfig("src/clients/database.py", "python/extensions/sqlite/client.py.tpl"),
                TemplateConfig("tests/unit/clients/test_database.py", "python/extensions/sqlite/test_client.py.tpl"),
                TemplateConfig("src/config/settings.py", "python/core/config/settings.py.tpl", {"database": "sqlite"}),
                TemplateConfig(".env.example", "python/extensions/sqlite/env.example.tpl"),
                TemplateConfig(".gitignore", "python/extensions/sqlite/gitignore.tpl"),
                TemplateConfig(".dockerignore", "python/extensions/sqlite/dockerignore.tpl"),
                TemplateConfig("migrations/001_initial.sql", "python/extensions/sqlite/migration.sql.tpl"),
                TemplateConfig("docs/operations/sqlite.md", "python/extensions/sqlite/operations.md.tpl"),
            ),
            dependencies=SQLITE_DEPENDENCIES,
            directories=("migrations",),
        )
        self._register_extension(Extension(sqlite_config))
        mysql_config = ExtensionConfig(
            name="mysql",
            extension_type="database",
            templates=(
                TemplateConfig("src/clients/database.py", "python/extensions/mysql/client.py.tpl"),
                TemplateConfig("tests/unit/clients/test_database.py", "python/extensions/mysql/test_client.py.tpl"),
                TemplateConfig("src/config/settings.py", "python/core/config/settings.py.tpl", {"database": "mysql"}),
                TemplateConfig(".env.example", "python/extensions/mysql/env.example.tpl"),
                TemplateConfig(".gitignore", "python/extensions/mysql/gitignore.tpl"),
                TemplateConfig(".dockerignore", "python/extensions/mysql/dockerignore.tpl"),
                TemplateConfig("migrations/001_initial.sql", "python/extensions/mysql/migration.sql.tpl"),
                TemplateConfig("docs/operations/mysql.md", "python/extensions/mysql/operations.md.tpl"),
            ),
            dependencies=MYSQL_DEPENDENCIES,
            directories=("migrations",),
        )
        self._register_extension(Extension(mysql_config))

        redis_config = ExtensionConfig(
            name="redis",
            extension_type="cache",
            templates=(
                TemplateConfig("src/clients/cache.py", "python/extensions/cache/redis_client.py.tpl"),
                TemplateConfig("tests/unit/clients/test_cache.py", "python/extensions/cache/test_redis_client.py.tpl"),
            ),
            dependencies=REDIS_DEPENDENCIES,
        )
        self._register_extension(Extension(redis_config))

        jwt_config = ExtensionConfig(
            name="jwt",
            extension_type="auth",
            templates=(
                TemplateConfig("src/handler/auth.py", "python/extensions/auth/jwt_auth.py.tpl"),
                TemplateConfig("tests/unit/handler/test_auth.py", "python/extensions/auth/test_jwt_auth.py.tpl"),
            ),
            dependencies=JWT_DEPENDENCIES,
        )
        self._register_extension(Extension(jwt_config))

    def _register_extension(self, extension: Extension) -> None:
        ext_type = extension.config.extension_type
        if ext_type not in self._extensions:
            self._extensions[ext_type] = {}

        self._extensions[ext_type][extension.config.name] = extension

    def apply_extensions(
        self,
        writer: ExtensionWriter,
        database: str | None = None,
        cache: str | None = None,
        auth: str | None = None
    ) -> list[str]:
        """Apply the selected extensions; return the labels of those added."""
        extensions_added: list[str] = []
        for extension, label in self._selected(database, cache, auth):
            extension.apply(writer)
            extensions_added.append(label)
        return extensions_added

    def dependencies(
        self,
        database: str | None = None,
        cache: str | None = None,
        auth: str | None = None,
    ) -> tuple[PythonDependency, ...]:
        """Return the main-group packages the selected extensions need."""
        return tuple(
            dependency
            for extension, _ in self._selected(database, cache, auth)
            for dependency in extension.config.dependencies
        )

    def _selected(
        self, database: str | None, cache: str | None, auth: str | None
    ) -> list[tuple[Extension, str]]:
        """Return the selected extensions with their log labels, in application order."""
        selections = (
            ("database", database, "database"),
            ("cache", cache, "cache"),
            ("auth", auth, "authentication"),
        )
        return [
            (self._extensions[extension_type][name], f"{name.upper()} {label}")
            for extension_type, name, label in selections
            if name and self._has_extension(extension_type, name)
        ]

    def _has_extension(self, extension_type: str, name: str) -> bool:
        return (
            extension_type in self._extensions
            and name in self._extensions[extension_type]
        )
