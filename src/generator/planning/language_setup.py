"""Static language setup plans for service generators."""

from collections.abc import Sequence

from src.generator.planning.file_plan import ContentFile
from src.stack.types import TemplateConfig
from src.utils.types import TemplateVars

CPP_ROUTES_HEADER_CONTENT = """#pragma once

namespace api {
class Routes {
public:
  Routes() = default;
};
} // namespace api
"""

CPP_USER_HEADER_CONTENT = """#pragma once

#include <string>

namespace model {
struct User {
  std::string id;
  std::string email;
};
} // namespace model
"""

CPP_MAIN_CONTENT = """#include <iostream>

int main() {
  std::cout << "Hello World" << std::endl;
  return 0;
}
"""

TYPESCRIPT_ENV_EXAMPLE_CONTENT = """HOST=0.0.0.0
PORT=8080
LOG_LEVEL=info
"""

TYPESCRIPT_POSTGRES_ENV_EXAMPLE_CONTENT = (
    f"{TYPESCRIPT_ENV_EXAMPLE_CONTENT}DATABASE_URL=postgres://postgres:postgres@127.0.0.1:5432/postgres\n"
)
TYPESCRIPT_SQLITE_ENV_EXAMPLE_CONTENT = f"{TYPESCRIPT_ENV_EXAMPLE_CONTENT}SQLITE_PATH=data/app.sqlite3\n"
TYPESCRIPT_MYSQL_ENV_EXAMPLE_CONTENT = f"{TYPESCRIPT_ENV_EXAMPLE_CONTENT}DATABASE_URL=mysql://app:app@127.0.0.1:3306/app\n"
PYTHON_FASTAPI_SMOKE_TEST_CONTENT = '''"""Smoke tests: the generated service must serve its own health route."""

from fastapi.testclient import TestClient

from src.main import create_app


def test_healthz_reports_ok() -> None:
    client = TestClient(create_app())

    response = client.get("/healthz")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"]
'''

PYTHON_MINIMAL_SMOKE_TEST_CONTENT = '''"""Smoke tests: the generated service must report its own health."""

from src.main import health_check


async def test_health_check_reports_ok() -> None:
    payload = await health_check()

    assert payload["status"] == "ok"
'''


def python_init_content_files(package_paths: Sequence[str]) -> tuple[ContentFile, ...]:
    """Return Python package marker files for generated package directories."""
    return tuple(ContentFile(f"{package_path}/__init__.py", "") for package_path in package_paths)


def python_service_content_files(*, framework: str | None = None, route_policy: bool = False) -> tuple[ContentFile, ...]:
    """Return direct content files for Python services.

    The core template plan renders `.env.example` and, with `--example`, the
    sample migration; the SQLite and MySQL extensions replace the env file with their own.
    """
    smoke_test = PYTHON_MINIMAL_SMOKE_TEST_CONTENT if framework == "minimal" else PYTHON_FASTAPI_SMOKE_TEST_CONTENT
    if route_policy and framework != "minimal":
        smoke_test += '    assert client.head("/healthz").status_code == 200\n'
    return (ContentFile("tests/test_smoke.py", smoke_test),)


RUST_SQLITE_TEMPLATES: tuple[TemplateConfig, ...] = (
    TemplateConfig("src/clients/database.rs", "rust/extensions/sqlite/database.rs.tpl"),
    TemplateConfig("src/clients/database/tests.rs", "rust/extensions/sqlite/database_tests.rs.tpl"),
    TemplateConfig("migrations/001_initial.sql", "rust/extensions/sqlite/migration.sql.tpl"),
    TemplateConfig("docs/operations/sqlite.md", "rust/extensions/sqlite/operations.md.tpl"),
    TemplateConfig(".dockerignore", "rust/extensions/sqlite/dockerignore.tpl"),
)

RUST_MYSQL_TEMPLATES: tuple[TemplateConfig, ...] = (
    TemplateConfig("src/clients/database.rs", "rust/extensions/mysql/database.rs.tpl"),
    TemplateConfig("src/clients/database/tests.rs", "rust/extensions/mysql/database_tests.rs.tpl"),
    TemplateConfig("migrations/001_initial.sql", "rust/extensions/mysql/migration.sql.tpl"),
    TemplateConfig("docs/operations/mysql.md", "rust/extensions/mysql/operations.md.tpl"),
    TemplateConfig(".dockerignore", "rust/extensions/mysql/dockerignore.tpl"),
)


def rust_service_content_templates(
    *,
    include_redis_cache: bool = False,
    include_jwt_auth: bool = False,
    include_sqlite_database: bool = False,
    include_mysql_database: bool = False,
) -> tuple[TemplateConfig, ...]:
    """Return source templates written as direct content for Rust services."""
    templates: tuple[TemplateConfig, ...] = (
        TemplateConfig("src/api/mod.rs", "rust/src/api/mod.rs.tpl"),
        TemplateConfig("src/model/mod.rs", "rust/src/model/mod.rs.tpl"),
        TemplateConfig("tests/api/mod.rs", "rust/tests/api/mod.rs.tpl"),
        TemplateConfig("tests/model/mod.rs", "rust/tests/model/mod.rs.tpl"),
        TemplateConfig(
            "src/main.rs",
            "rust/src/main.rs.tpl",
            {
                "include_redis_cache": include_redis_cache,
                "include_jwt_auth": include_jwt_auth,
                "include_sqlite_database": include_sqlite_database,
                "include_mysql_database": include_mysql_database,
            },
        ),
    )
    if include_redis_cache or include_sqlite_database or include_mysql_database:
        clients_vars: TemplateVars = {
            "include_redis_cache": include_redis_cache,
            "include_sqlite_database": include_sqlite_database,
            "include_mysql_database": include_mysql_database,
        }
        templates = (*templates, TemplateConfig("src/clients/mod.rs", "rust/src/clients/mod.rs.tpl", clients_vars))
    if include_jwt_auth:
        templates = (*templates, TemplateConfig("src/handler/mod.rs", "rust/src/handler/mod.rs.tpl"))
    return templates


def cpp_service_content_files() -> tuple[ContentFile, ...]:
    return (
        ContentFile("src/api/routes.hpp", CPP_ROUTES_HEADER_CONTENT),
        ContentFile("src/model/user.hpp", CPP_USER_HEADER_CONTENT),
        ContentFile("src/main.cpp", CPP_MAIN_CONTENT),
    )


def go_service_content_files() -> tuple[ContentFile, ...]:
    return (
        ContentFile("src/api/.gitkeep", ""),
        ContentFile("src/model/.gitkeep", ""),
        ContentFile("tests/api/.gitkeep", ""),
        ContentFile("tests/model/.gitkeep", ""),
    )


def go_service_content_templates(*, route_policy: bool = False) -> tuple[TemplateConfig, ...]:
    """Return source templates written as direct content for Go services."""
    return (
        TemplateConfig("src/main.go", "go/src/main.go.tpl"),
        TemplateConfig("src/api/health.go", "go/src/api/health.go.tpl", {"route_policy": route_policy}),
        TemplateConfig("src/model/user.go", "go/src/model/user.go.tpl"),
        TemplateConfig("tests/api/health_test.go", "go/tests/api/health_test.go.tpl", {"route_policy": route_policy}),
    )


def typescript_service_templates(
    *,
    include_postgres_database: bool = False,
    include_sqlite_database: bool = False,
    include_mysql_database: bool = False,
    include_jwt_auth: bool = False,
) -> tuple[TemplateConfig, ...]:
    """Return template files for TypeScript services."""
    template_vars: TemplateVars = {"database": "postgres"} if include_postgres_database else {}
    if include_sqlite_database:
        template_vars = {"database": "sqlite"}
    if include_mysql_database:
        template_vars = {"database": "mysql"}
    if include_jwt_auth:
        template_vars = {**template_vars, "auth": "jwt"}
    templates: tuple[TemplateConfig, ...] = (
        TemplateConfig("src/main.ts", "typescript/src/main.ts.tpl", template_vars),
        TemplateConfig("src/config/env.ts", "typescript/src/config/env.ts.tpl", template_vars),
        TemplateConfig("src/routes/health.ts", "typescript/src/routes/health.ts.tpl", template_vars),
        TemplateConfig("tests/health.test.ts", "typescript/tests/health.test.ts.tpl", template_vars),
    )
    if include_postgres_database:
        templates = (
            *templates,
            TemplateConfig("tests/database.test.ts", "typescript/tests/database.test.ts.tpl", template_vars),
        )
    if include_sqlite_database:
        templates = (*templates, *typescript_sqlite_templates())
    if include_mysql_database:
        templates = (*templates, *typescript_mysql_templates())
    if include_jwt_auth:
        templates = (
            *templates,
            TemplateConfig("src/handler/auth.ts", "typescript/extensions/auth/jwt.ts.tpl"),
            TemplateConfig("tests/auth.test.ts", "typescript/extensions/auth/auth.test.ts.tpl"),
            TemplateConfig("tests/auth-config.test.ts", "typescript/extensions/auth/auth-config.test.ts.tpl"),
        )
    return templates


def typescript_sqlite_templates() -> tuple[TemplateConfig, ...]:
    """Return the SQLite client, capability tests, seed, ignore file and guide for TypeScript services."""
    return (
        TemplateConfig("src/clients/database.ts", "typescript/extensions/sqlite/database.ts.tpl"),
        TemplateConfig("tests/database.test.ts", "typescript/extensions/sqlite/database.test.ts.tpl"),
        TemplateConfig("migrations/001_initial.sql", "typescript/extensions/sqlite/migration.sql.tpl"),
        TemplateConfig(".dockerignore", "typescript/extensions/sqlite/dockerignore.tpl"),
        TemplateConfig("docs/operations/sqlite.md", "typescript/extensions/sqlite/operations.md.tpl"),
    )


def typescript_mysql_templates() -> tuple[TemplateConfig, ...]:
    """Return the MySQL client, its tests, seed, ignore file and guide for TypeScript services."""
    return (
        TemplateConfig("src/clients/database.ts", "typescript/extensions/mysql/database.ts.tpl"),
        TemplateConfig("tests/database.test.ts", "typescript/extensions/mysql/database.test.ts.tpl"),
        TemplateConfig("migrations/001_initial.sql", "typescript/extensions/mysql/migration.sql.tpl"),
        TemplateConfig(".dockerignore", "typescript/extensions/mysql/dockerignore.tpl"),
        TemplateConfig("docs/operations/mysql.md", "typescript/extensions/mysql/operations.md.tpl"),
    )


def typescript_service_content_files(
    *,
    include_postgres_database: bool = False,
    include_sqlite_database: bool = False,
    include_mysql_database: bool = False,
    include_jwt_auth: bool = False,
    service_name: str = "service",
) -> tuple[ContentFile, ...]:
    """Return direct content files for TypeScript services."""
    env_content = TYPESCRIPT_POSTGRES_ENV_EXAMPLE_CONTENT if include_postgres_database else TYPESCRIPT_ENV_EXAMPLE_CONTENT
    if include_sqlite_database:
        env_content = TYPESCRIPT_SQLITE_ENV_EXAMPLE_CONTENT
    if include_mysql_database:
        env_content = TYPESCRIPT_MYSQL_ENV_EXAMPLE_CONTENT
    if include_jwt_auth:
        env_content += f"JWT_SECRET=\nJWT_ALGORITHM=HS256\nJWT_ISSUER={service_name}\nJWT_ACCESS_TOKEN_SECONDS=1800\n"
    return (ContentFile(".env.example", env_content),)
