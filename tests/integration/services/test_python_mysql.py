"""MySQL services record the database, generate working seeds, and run against a real server."""

import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib

import pytest

from src.generator.inspection.drift import inspect_drift
from src.generator.manifest.scaffold_contract import ScaffoldContract, ScaffoldServiceExtensions
from src.generator.service import ServiceGenerator
from src.utils.errors import ExtensionError

LOCAL_URL = "mysql://app:app@127.0.0.1:3306/app"
SEEDS = (
    ".dockerignore",
    ".env.example",
    ".gitignore",
    "docs/operations/mysql.md",
    "migrations/001_initial.sql",
    "src/clients/database.py",
    "src/config/settings.py",
    "tests/unit/clients/test_database.py",
)


@pytest.mark.parametrize("cache,auth", [(None, None), ("redis", "jwt")])
def test_python_mysql_generation_records_the_database_and_writes_its_seeds(
    tmp_path: Path, cache: str | None, auth: str | None
) -> None:
    ServiceGenerator(
        "orders-api", "python", False, {}, root=str(tmp_path), database="mysql", cache=cache, auth=auth
    ).create()
    project = tmp_path / "orders-api"
    manifest = json.loads((project / ".kickstart/scaffold.json").read_text())

    assert manifest["schema_version"] == "4.0"
    assert ScaffoldContract.from_manifest(manifest).service_extensions == ScaffoldServiceExtensions(
        database="mysql", cache=cache, auth=auth
    )
    assert {path: manifest["ownership"][path] for path in SEEDS} == dict.fromkeys(SEEDS, "seed")
    dependencies = tomllib.loads((project / "pyproject.toml").read_text())["tool"]["poetry"]["dependencies"]
    assert dependencies["asyncmy"] == ">=0.3.0,<0.4"
    assert dependencies["cryptography"] == ">=46,<52"
    assert not {"asyncpg", "psycopg", "aiosqlite"} & set(dependencies)
    assert f'database_url: str = "{LOCAL_URL}"' in (project / "src/config/settings.py").read_text()
    environment = (project / ".env.example").read_text()
    assert f"DATABASE_URL={LOCAL_URL}" in environment
    assert "SQLITE_PATH" not in environment and "{{" not in environment
    assert "import asyncmy" in (project / "src/clients/database.py").read_text()
    assert "mysql" in (project / "tests/unit/clients/test_database.py").read_text()
    guide = (project / "docs/operations/mysql.md").read_text()
    assert "--name orders-api-mysql" in guide and "MYSQL_PASSWORD=app" in guide and "mysql:8.4" in guide
    for name in [".gitignore", ".dockerignore"]:
        assert ".env" in (project / name).read_text().splitlines(), name

    script = (project / "migrations/001_initial.sql").read_text()
    assert "CREATE TABLE IF NOT EXISTS example_items" in script
    assert "ENGINE=InnoDB" in script and "CHARSET=utf8mb4" in script
    assert "JSONB" not in script and "BEGIN" not in script
    for path in project.rglob("*.py"):
        ast.parse(path.read_text())

    fact = next(fact for fact in inspect_drift(project).facts if fact.fact == "extensions.database")
    assert (fact.value, fact.status) == ("mysql", "supported")


@pytest.mark.parametrize(
    "language,runtime,framework",
    [
        ("typescript", "container", None),
        ("rust", "container", None),
        ("go", "container", None),
        ("cpp", "container", None),
        ("python", "container", "minimal"),
        ("typescript", "cloudflare-workers", None),
        ("rust", "cloudflare-workers", None),
    ],
)
def test_mysql_unsupported_profiles_fail_without_project_output(
    tmp_path: Path, language: str, runtime: str, framework: str | None
) -> None:
    generator = ServiceGenerator(
        "unsupported", language, False, {}, root=str(tmp_path), runtime=runtime, framework=framework, database="mysql"
    )

    with pytest.raises(ExtensionError, match="database extension 'mysql' is not supported"):
        generator.create()

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("example", [False, True], ids=["mysql", "mysql-example"])
def test_generated_mysql_contract(tmp_path: Path, example: bool) -> None:
    if not os.environ.get("KICKSTART_TEST_MYSQL_DSN"):
        pytest.skip("set KICKSTART_TEST_MYSQL_DSN to a disposable MySQL server")

    ServiceGenerator("api", "python", False, {}, root=str(tmp_path), database="mysql", example=example).create()
    project = tmp_path / "api"
    probe = Path(__file__).parents[2] / "fixtures" / "python_mysql_probe.py"
    # A separate process imports the generated src package, not kickstart's src.
    result = subprocess.run(
        [
            os.environ.get("KICKSTART_GENERATED_PYTHON", sys.executable),
            str(probe),
            "example" if example else "plain",
        ],
        cwd=project,
        env={**os.environ, "PYTHONPATH": str(project)},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
