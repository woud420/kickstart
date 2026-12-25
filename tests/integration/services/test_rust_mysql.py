"""MySQL is a Rust container capability built on sqlx, checked against a real server with cargo."""

import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest
from jsonschema import validate

from scripts.bootstrap_eval import audit_capability_tests
from src.generator.inspection.drift import inspect_drift
from src.generator.service import ServiceGenerator

LOCAL_URL = "mysql://app:app@127.0.0.1:3306/app"
SEEDS = (
    ".dockerignore",
    ".env.example",
    "docs/operations/mysql.md",
    "migrations/001_initial.sql",
    "src/clients/database.rs",
    "src/clients/database/tests.rs",
)


@pytest.mark.parametrize("cache,auth", [(None, None), ("redis", "jwt")])
def test_rust_mysql_scaffold_records_and_proves_the_capability(
    cache: str | None, auth: str | None, repo_root: Path, tmp_path: Path
) -> None:
    ServiceGenerator(
        "orders-api", "rust", False, {}, root=str(tmp_path), database="mysql", cache=cache, auth=auth
    ).create()
    project = tmp_path / "orders-api"
    manifest = json.loads((project / ".kickstart/scaffold.json").read_text())
    validate(manifest, json.loads((repo_root / "docs/contracts/scaffold-4.0.schema.json").read_text()))
    expected_extensions = {"database": "mysql", **({"cache": cache} if cache else {}), **({"auth": auth} if auth else {})}
    assert manifest["extensions"] == expected_extensions
    assert {path: manifest["ownership"][path] for path in SEEDS} == dict.fromkeys(SEEDS, "seed")

    cargo = tomllib.loads((project / "Cargo.toml").read_text())
    assert cargo["dependencies"]["sqlx"] == {
        "version": "0.9",
        "default-features": False,
        "features": ["mysql", "runtime-tokio", "tls-rustls-ring-webpki"],
    }
    assert {"url", "percent-encoding"} <= cargo["dependencies"].keys()
    assert "rusqlite" not in cargo["dependencies"] and "dev-dependencies" not in cargo
    assert ("redis" in cargo["dependencies"]) == (cache == "redis")

    modules = (project / "src/clients/mod.rs").read_text()
    assert modules == ("pub mod cache;\n" if cache else "") + "pub mod database;\n"
    assert (project / "src/main.rs").read_text().startswith("mod clients;\n")
    client = (project / "src/clients/database.rs").read_text()
    assert f'DEFAULT_DATABASE_URL: &str = "{LOCAL_URL}"' in client
    assert 'execute("ROLLBACK")' in client and "MySqlSslMode::Disabled" in client
    assert "mysql-rsa" not in (project / "Cargo.toml").read_text()
    environment = (project / ".env.example").read_text()
    assert f"DATABASE_URL={LOCAL_URL}\n" in environment and "SQLITE_PATH" not in environment

    for name in [".gitignore", ".dockerignore"]:
        assert ".env" in (project / name).read_text().splitlines(), name
    guide = (project / "docs/operations/mysql.md").read_text()
    assert "--name orders-api-mysql" in guide and "/var/lib/mysql/ca.pem" in guide
    script = (project / "migrations/001_initial.sql").read_text()
    assert "ENGINE=InnoDB" in script and "CHARSET=utf8mb4" in script

    assert audit_capability_tests(project) == ()
    assert _database_fact(project) == ("mysql", "supported", "found dependency sqlx, path src/clients/database.rs")
    (project / "src/clients/database.rs").unlink()
    assert _database_fact(project) == ("mysql", "supported", "found dependency sqlx")


def _database_fact(project: Path) -> tuple[str, str, str]:
    report = inspect_drift(project)
    assert report.in_sync
    fact = next(fact for fact in report.facts if fact.fact == "extensions.database")
    return fact.value, fact.status, fact.detail


def test_generated_rust_mysql_contract(tmp_path: Path) -> None:
    if not os.environ.get("KICKSTART_TEST_MYSQL_DSN"):
        pytest.skip("set KICKSTART_TEST_MYSQL_DSN to a disposable MySQL server")
    cargo = shutil.which("cargo")
    assert cargo, "the Rust MySQL contract builds the generated client with cargo"

    ServiceGenerator("api", "rust", False, {}, root=str(tmp_path), database="mysql").create()
    project = tmp_path / "api"
    # The probe is a module of the generated client, so it reaches its private helpers.
    shutil.copy(Path(__file__).parents[2] / "fixtures" / "rust_mysql_probe.rs", project / "src/clients/database/contract.rs")
    with (project / "src/clients/database.rs").open("a") as client:
        client.write("\n#[cfg(test)]\nmod contract;\n")
    result = subprocess.run(
        [cargo, "test", "--quiet", "contract"], cwd=project, capture_output=True, text=True, timeout=900
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed" in result.stdout, result.stdout
