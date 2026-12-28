"""Rust SQLite services record the extension and keep their seeds, tests and exclusions."""

import json
import sqlite3
import tomllib
from contextlib import closing
from pathlib import Path

import pytest

from src.generator.inspection.drift import inspect_drift
from src.generator.manifest.scaffold_contract import ScaffoldContract
from src.generator.service import ServiceGenerator
from src.utils.errors import ExtensionError


@pytest.mark.parametrize("cache,auth", [(None, None), ("redis", "jwt")])
def test_rust_sqlite_generation_has_working_metadata_and_seeds(
    tmp_path: Path, cache: str | None, auth: str | None
) -> None:
    ServiceGenerator(
        "local-api", "rust", False, {}, root=str(tmp_path), database="sqlite", cache=cache, auth=auth
    ).create()
    project = tmp_path / "local-api"
    manifest = json.loads((project / ".kickstart/scaffold.json").read_text())
    contract = ScaffoldContract.from_manifest(manifest)

    assert manifest["schema_version"] == "4.0"
    assert contract.service_extensions.database == "sqlite"
    assert contract.service_extensions.cache == cache
    assert contract.service_extensions.auth == auth
    report = inspect_drift(project)
    assert report.in_sync
    assert [fact.detail for fact in report.facts if fact.fact == "extensions.database"] == [
        "found dependency rusqlite, path src/clients/database.rs"
    ]

    cargo = tomllib.loads((project / "Cargo.toml").read_text())
    assert cargo["dependencies"]["rusqlite"] == {"version": "0.43", "features": ["bundled"]}
    assert cargo["dev-dependencies"] == {"tempfile": "3"}
    assert ("redis" in cargo["dependencies"]) == (cache == "redis")
    assert ("jsonwebtoken" in cargo["dependencies"]) == (auth == "jwt")

    modules = (project / "src/clients/mod.rs").read_text()
    assert modules == ("pub mod cache;\n" if cache else "") + "pub mod database;\n"
    assert (project / "src/main.rs").read_text().startswith("mod clients;\n")
    client = (project / "src/clients/database.rs").read_text()
    assert "pub fn connect_database" in client and "mod tests;" in client
    tests = (project / "src/clients/database/tests.rs").read_text()
    assert "transaction" in tests and "../../../migrations/001_initial.sql" in tests
    assert "SQLITE_PATH=data/app.sqlite3\n" in (project / ".env.example").read_text()
    assert "web::block" in (project / "docs/operations/sqlite.md").read_text()
    for name in [".gitignore", ".dockerignore"]:
        content = (project / name).read_text()
        assert "target/" in content and "data/" in content and ".env" in content and "*.sqlite3" in content

    script = (project / "migrations/001_initial.sql").read_text()
    with closing(sqlite3.connect(tmp_path / "migration-probe.sqlite3")) as connection:
        connection.executescript(script)
        connection.execute("INSERT INTO example_items (name) VALUES (?)", ("probe",))
        assert connection.execute("SELECT name FROM example_items").fetchone() == ("probe",)


def test_rust_without_sqlite_keeps_its_previous_files(tmp_path: Path) -> None:
    ServiceGenerator("plain", "rust", False, {}, root=str(tmp_path), cache="redis").create()
    project = tmp_path / "plain"

    assert (project / ".gitignore").read_text() == "target/\n"
    assert (project / "src/clients/mod.rs").read_text() == "pub mod cache;\n"
    assert "rusqlite" not in (project / "Cargo.toml").read_text()
    assert "dev-dependencies" not in (project / "Cargo.toml").read_text()
    for absent in [".dockerignore", "migrations", "docs/operations/sqlite.md", "src/clients/database.rs"]:
        assert not (project / absent).exists()


@pytest.mark.parametrize("runtime,database", [("container", "postgres"), ("cloudflare-workers", "sqlite")])
def test_rust_unsupported_databases_fail_without_project_output(tmp_path: Path, runtime: str, database: str) -> None:
    generator = ServiceGenerator(
        "unsupported", "rust", False, {}, root=str(tmp_path), runtime=runtime, database=database
    )

    with pytest.raises(ExtensionError, match=f"database extension '{database}' is not supported"):
        generator.create()

    assert not (tmp_path / "unsupported").exists()
