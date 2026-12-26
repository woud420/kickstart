"""Tests for service extension capability validation."""

import pytest

from src.generator.planning.service_capabilities import validate_service_extensions
from src.utils.errors import ExtensionError


def test_python_fastapi_container_accepts_implemented_extensions() -> None:
    selection = validate_service_extensions(
        language="python",
        runtime="container",
        framework=None,
        database="postgres",
        cache="redis",
        auth="jwt",
    )

    assert selection.database == "postgres"
    assert selection.cache == "redis"
    assert selection.auth == "jwt"


def test_rust_container_accepts_redis_cache_extension() -> None:
    selection = validate_service_extensions(
        language="rust",
        runtime="container",
        framework=None,
        database=None,
        cache="redis",
        auth=None,
    )

    assert selection.database is None
    assert selection.cache == "redis"
    assert selection.auth is None


def test_rust_container_accepts_jwt_auth_extension() -> None:
    selection = validate_service_extensions(
        language="rust",
        runtime="container",
        framework=None,
        database=None,
        cache=None,
        auth="jwt",
    )

    assert selection.database is None
    assert selection.cache is None
    assert selection.auth == "jwt"


@pytest.mark.parametrize("database", ["sqlite", "mysql"])
def test_rust_container_accepts_database_extensions(database: str) -> None:
    selection = validate_service_extensions(
        language="rust",
        runtime="container",
        framework=None,
        database=database,
        cache="redis",
        auth="jwt",
    )

    assert selection.database == database
    assert selection.cache == "redis"
    assert selection.auth == "jwt"


def test_typescript_container_accepts_postgres_database_extension() -> None:
    selection = validate_service_extensions(
        language="typescript",
        runtime="container",
        framework=None,
        database="postgres",
        cache=None,
        auth=None,
    )

    assert selection.database == "postgres"
    assert selection.cache is None
    assert selection.auth is None


def test_typescript_services_reject_redis_until_templates_exist() -> None:
    with pytest.raises(ExtensionError, match="typescript/container/default"):
        validate_service_extensions(
            language="typescript",
            runtime="container",
            framework=None,
            database=None,
            cache="redis",
            auth=None,
        )


@pytest.mark.parametrize("database", [None, "postgres"])
def test_typescript_container_accepts_jwt_auth_extension(database: str | None) -> None:
    selection = validate_service_extensions(
        language="typescript",
        runtime="container",
        framework=None,
        database=database,
        cache=None,
        auth="jwt",
    )

    assert selection.auth == "jwt"
    assert selection.database == database


@pytest.mark.parametrize("database", ["sqlite", "mysql"])
@pytest.mark.parametrize("auth", [None, "jwt"])
def test_typescript_container_accepts_local_and_mysql_database_extensions(database: str, auth: str | None) -> None:
    selection = validate_service_extensions(
        language="typescript",
        runtime="container",
        framework=None,
        database=database,
        cache=None,
        auth=auth,
    )

    assert selection.database == database
    assert selection.auth == auth


@pytest.mark.parametrize("database", ["sqlite", "mysql"])
def test_typescript_worker_rejects_container_database_extensions(database: str) -> None:
    with pytest.raises(ExtensionError, match=f"database extension '{database}' is not supported"):
        validate_service_extensions(
            language="typescript",
            runtime="cloudflare-workers",
            framework=None,
            database=database,
            cache=None,
            auth=None,
        )


@pytest.mark.parametrize(
    ("category", "kwargs"),
    [
        ("database", {"database": "postgres", "cache": None, "auth": None}),
    ],
)
def test_rust_container_rejects_unimplemented_extension_categories(
    category: str,
    kwargs: dict[str, str | None],
) -> None:
    with pytest.raises(ExtensionError, match=rf"{category} extension '.+' is not supported"):
        validate_service_extensions(
            language="rust",
            runtime="container",
            framework=None,
            **kwargs,
        )


def test_cloudflare_worker_services_reject_extensions() -> None:
    with pytest.raises(ExtensionError, match="auth extension 'jwt' is not supported"):
        validate_service_extensions(
            language="typescript",
            runtime="cloudflare-workers",
            framework=None,
            database=None,
            cache=None,
            auth="jwt",
        )


def test_python_minimal_services_reject_extensions() -> None:
    with pytest.raises(ExtensionError, match="database extension 'postgres' is not supported"):
        validate_service_extensions(
            language="python",
            runtime="container",
            framework="minimal",
            database="postgres",
            cache=None,
            auth=None,
        )


@pytest.mark.parametrize(
    ("category", "value", "kwargs"),
    [
        ("database", "mongodb", {"database": "mongodb", "cache": None, "auth": None}),
        ("cache", "memcached", {"database": None, "cache": "memcached", "auth": None}),
        ("auth", "oauth", {"database": None, "cache": None, "auth": "oauth"}),
    ],
)
def test_unimplemented_extension_values_reject(category: str, value: str, kwargs: dict[str, str | None]) -> None:
    with pytest.raises(ExtensionError, match=f"{category} extension '{value}' is not implemented"):
        validate_service_extensions(
            language="python",
            runtime="container",
            framework=None,
            **kwargs,
        )
