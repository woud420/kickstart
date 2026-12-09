"""SQLite is a TypeScript container capability built on node:sqlite, with or without JWT."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3

import pytest
from jsonschema import validate

from scripts.bootstrap_eval import audit_capability_tests
from src.generator.inspection.drift import inspect_drift
from tests.integration.conftest import KickstartRunner


@pytest.mark.parametrize("auth", [None, "jwt"])
def test_typescript_sqlite_scaffold_records_and_proves_the_capability(
    auth: str | None,
    kickstart_run: KickstartRunner,
    repo_root: Path,
    tmp_path: Path,
) -> None:
    args = ["create", "service", "local-api", "--lang", "ts", "--database", "sqlite"]
    if auth is not None:
        args.extend(["--auth", auth])
    completed = kickstart_run(*args, "--root", str(tmp_path), cwd=repo_root, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stdout + completed.stderr

    project = tmp_path / "local-api"
    manifest = json.loads((project / ".kickstart/scaffold.json").read_text())
    validate(manifest, json.loads((repo_root / "docs/contracts/scaffold-4.0.schema.json").read_text()))
    assert manifest["schema_version"] == "4.0"
    assert manifest["extensions"] == {"database": "sqlite", **({"auth": "jwt"} if auth else {})}

    package = json.loads((project / "package.json").read_text())
    declared = {**package["dependencies"], **package["devDependencies"]}
    assert not {"pg", "@types/pg", "better-sqlite3"} & declared.keys()
    assert ("jose" in declared) == (auth is not None)
    assert 'from "node:sqlite"' in (project / "src/clients/database.ts").read_text()
    assert "withDatabase" in (project / "tests/database.test.ts").read_text()

    environment = (project / ".env.example").read_text()
    assert "SQLITE_PATH=data/app.sqlite3\n" in environment
    assert "DATABASE_URL" not in environment
    assert ("JWT_SECRET=\n" in environment) == (auth is not None)
    settings = (project / "src/config/env.ts").read_text()
    assert 'SQLITE_PATH: z.string().trim().min(1).default("data/app.sqlite3")' in settings
    assert "DATABASE_URL" not in settings

    for name in [".gitignore", ".dockerignore"]:
        ignored = (project / name).read_text().splitlines()
        assert {".env", "*.sqlite3", "*.sqlite3-*"} <= set(ignored)
        assert "/data/" in ignored or "data/" in ignored
    dockerfile = (project / "Dockerfile").read_text()
    assert dockerfile.index("RUN mkdir -p data && chown bun:bun data") < dockerfile.index("USER 1000:1000")
    assert "data/app.sqlite3" in (project / "docs/operations/sqlite.md").read_text()

    with closing(sqlite3.connect(tmp_path / "migration-probe.sqlite3")) as connection:
        connection.executescript((project / "migrations/001_initial.sql").read_text())
        connection.execute("INSERT INTO example_items (name) VALUES (?)", ("probe",))
        assert connection.execute("SELECT name FROM example_items").fetchone() == ("probe",)

    assert audit_capability_tests(project) == ()
    report = inspect_drift(project)
    assert report.in_sync
    database_fact = next(fact for fact in report.facts if fact.fact == "extensions.database")
    assert (database_fact.value, database_fact.status) == ("sqlite", "supported")
    assert database_fact.detail == "found path src/clients/database.ts"
