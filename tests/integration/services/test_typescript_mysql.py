"""MySQL is a TypeScript container capability built on mysql2, checked against a real server on Bun."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from jsonschema import validate

from scripts.bootstrap_eval import audit_capability_tests
from src.generator.inspection.drift import inspect_drift
from src.generator.service import ServiceGenerator
from tests.integration.conftest import KickstartRunner

LOCAL_URL = "mysql://app:app@127.0.0.1:3306/app"
SEEDS = (
    ".dockerignore",
    ".env.example",
    "docs/operations/mysql.md",
    "migrations/001_initial.sql",
    "src/clients/database.ts",
    "src/config/env.ts",
    "tests/database.test.ts",
)


@pytest.mark.parametrize("auth", [None, "jwt"])
def test_typescript_mysql_scaffold_records_and_proves_the_capability(
    auth: str | None,
    kickstart_run: KickstartRunner,
    repo_root: Path,
    tmp_path: Path,
) -> None:
    args = ["create", "service", "orders-api", "--lang", "ts", "--database", "mysql"]
    if auth is not None:
        args.extend(["--auth", auth])
    completed = kickstart_run(*args, "--root", str(tmp_path), cwd=repo_root, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stdout + completed.stderr

    project = tmp_path / "orders-api"
    manifest = json.loads((project / ".kickstart/scaffold.json").read_text())
    validate(manifest, json.loads((repo_root / "docs/contracts/scaffold-4.0.schema.json").read_text()))
    assert manifest["extensions"] == {"database": "mysql", **({"auth": "jwt"} if auth else {})}
    assert {path: manifest["ownership"][path] for path in SEEDS} == dict.fromkeys(SEEDS, "seed")

    package = json.loads((project / "package.json").read_text())
    declared = {**package["dependencies"], **package["devDependencies"]}
    assert package["dependencies"]["mysql2"] == "^3.26.0"
    assert not {"pg", "@types/pg", "better-sqlite3"} & declared.keys()
    assert ("jose" in declared) == (auth is not None)

    client = (project / "src/clients/database.ts").read_text()
    assert 'from "mysql2/promise"' in client
    assert "resetOnRelease: true" in client and "allowPublicKeyRetrieval" not in client
    environment = (project / ".env.example").read_text()
    assert f"DATABASE_URL={LOCAL_URL}\n" in environment
    assert "SQLITE_PATH" not in environment and "{{" not in environment
    assert ("JWT_SECRET=\n" in environment) == (auth is not None)
    settings = (project / "src/config/env.ts").read_text()
    assert f'DATABASE_URL: z.string().url().default("{LOCAL_URL}")' in settings

    for name in [".gitignore", ".dockerignore"]:
        assert ".env" in (project / name).read_text().splitlines(), name
    assert "mkdir -p data" not in (project / "Dockerfile").read_text()
    guide = (project / "docs/operations/mysql.md").read_text()
    assert "--name orders-api-mysql" in guide and "MYSQL_PASSWORD=app" in guide and "mysql:8.4" in guide
    script = (project / "migrations/001_initial.sql").read_text()
    assert "CREATE TABLE IF NOT EXISTS example_items" in script
    assert "ENGINE=InnoDB" in script and "CHARSET=utf8mb4" in script

    assert audit_capability_tests(project) == ()
    report = inspect_drift(project)
    assert report.in_sync
    fact = next(fact for fact in report.facts if fact.fact == "extensions.database")
    assert (fact.value, fact.status) == ("mysql", "supported")


def test_generated_typescript_mysql_contract(tmp_path: Path) -> None:
    if not os.environ.get("KICKSTART_TEST_MYSQL_DSN"):
        pytest.skip("set KICKSTART_TEST_MYSQL_DSN to a disposable MySQL server")
    bun = shutil.which("bun")
    assert bun, "the TypeScript MySQL contract runs the generated client on Bun"

    ServiceGenerator("api", "typescript", False, {}, root=str(tmp_path), database="mysql").create()
    project = tmp_path / "api"
    install = subprocess.run([bun, "install"], cwd=project, capture_output=True, text=True, timeout=300)
    assert install.returncode == 0, install.stdout + install.stderr
    # The probe sits in the project so it resolves mysql2 and the generated modules from there.
    shutil.copy(Path(__file__).parents[2] / "fixtures" / "typescript_mysql_probe.ts", project / "probe.ts")
    result = subprocess.run([bun, "probe.ts"], cwd=project, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
