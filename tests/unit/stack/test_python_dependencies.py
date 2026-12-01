import pytest

from src.stack.python_dependencies import (
    FASTAPI_SERVICE_DEPENDENCIES,
    POSTGRES_DEPENDENCIES,
    REDIS_DEPENDENCIES,
    DuplicateDependencyError,
    PythonDependency,
    PythonDependencyPlan,
    python_service_dependency_plan,
)
from src.utils.extension_manager import ExtensionManager


def test_toml_entry_renders_plain_and_extras_requirements() -> None:
    assert PythonDependency("httpx", ">=0.28,<1").toml_entry() == 'httpx = ">=0.28,<1"'
    assert (
        PythonDependency("psycopg", ">=3.2,<4", ("binary",)).toml_entry()
        == 'psycopg = { version = ">=3.2,<4", extras = ["binary"] }'
    )


def test_plan_rejects_a_package_declared_twice_in_one_group() -> None:
    redis = PythonDependency("redis", ">=7,<8")

    with pytest.raises(DuplicateDependencyError, match="redis"):
        PythonDependencyPlan(main=(redis, redis))


def test_minimal_service_declares_no_runtime_packages() -> None:
    plan = python_service_dependency_plan("minimal")

    assert plan.main == ()
    assert "pytest-asyncio" in {dependency.name for dependency in plan.dev}


def test_fastapi_service_appends_extension_packages_after_the_framework() -> None:
    plan = python_service_dependency_plan(None, (*POSTGRES_DEPENDENCIES, *REDIS_DEPENDENCIES))

    assert plan.main == (*FASTAPI_SERVICE_DEPENDENCIES, *POSTGRES_DEPENDENCIES, *REDIS_DEPENDENCIES)
    assert plan.template_vars()["main_dependencies"][0] == 'fastapi = ">=0.124,<1"'


def test_runtime_group_never_carries_test_or_lint_tools() -> None:
    manager = ExtensionManager()
    main = python_service_dependency_plan(None, manager.dependencies("postgres", "redis", "jwt")).main

    assert not {"pytest", "pytest-asyncio", "pytest-cov", "ruff", "mypy", "black"} & {dep.name for dep in main}


def test_extension_dependencies_follow_database_cache_auth_order() -> None:
    names = [dependency.name for dependency in ExtensionManager().dependencies(database="sqlite", cache="redis", auth="jwt")]

    assert names == ["aiosqlite", "redis", "python-jose", "bcrypt", "python-multipart"]
    assert ExtensionManager().dependencies() == ()
