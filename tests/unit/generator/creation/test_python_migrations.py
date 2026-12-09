"""Python services ship a users migration only as --example sample code."""

from pathlib import Path

import pytest

from src.generator.service import ServiceGenerator


def _project(tmp_path: Path, database: str | None, *, example: bool) -> Path:
    ServiceGenerator("svc", "python", False, {}, root=str(tmp_path), database=database, example=example).create()
    return tmp_path / "svc"


def test_postgres_example_ships_the_postgres_users_migration(tmp_path: Path) -> None:
    migration = (_project(tmp_path, "postgres", example=True) / "migrations/001_initial.sql").read_text()

    assert migration.startswith("-- Database migrations for svc\n")
    assert 'CREATE EXTENSION IF NOT EXISTS "uuid-ossp";' in migration
    assert "CREATE TABLE IF NOT EXISTS user_profiles" in migration


def test_example_without_a_database_ships_the_core_users_migration(tmp_path: Path) -> None:
    migration = (_project(tmp_path, None, example=True) / "migrations/001_initial.sql").read_text()

    assert migration.startswith("-- Initial database schema\n")
    assert "user_profiles" not in migration


@pytest.mark.parametrize("database", [None, "postgres"])
def test_service_without_example_has_no_users_migration(tmp_path: Path, database: str | None) -> None:
    assert not (_project(tmp_path, database, example=False) / "migrations").exists()


@pytest.mark.parametrize("example", [False, True])
def test_sqlite_keeps_its_own_seed_with_or_without_example(tmp_path: Path, example: bool) -> None:
    migration = (_project(tmp_path, "sqlite", example=example) / "migrations/001_initial.sql").read_text()

    assert "example_items" in migration and "users" not in migration
