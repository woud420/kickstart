"""A Python service holds only the code and settings its options call for."""

import ast
import json
from pathlib import Path

import pytest

from src.generator.service import ServiceGenerator
from src.utils.errors import UnsupportedOptionError

SAMPLE_FILES = (
    "src/model/entities.py",
    "src/model/dto.py",
    "src/model/repository.py",
    "src/api/services.py",
    "src/routes/users.py",
)

EXTENSIONS = [
    pytest.param({}, id="default"),
    pytest.param({"database": "postgres"}, id="postgres"),
    pytest.param({"database": "sqlite"}, id="sqlite"),
    pytest.param({"database": "mysql"}, id="mysql"),
    pytest.param({"cache": "redis"}, id="redis"),
    pytest.param({"auth": "jwt"}, id="jwt"),
    pytest.param({"database": "postgres", "cache": "redis", "auth": "jwt"}, id="postgres-redis-jwt"),
]


def _generate(root: Path, **options: str | bool) -> Path:
    ServiceGenerator("api", "python", False, {}, root=str(root), **options).create()
    return root / "api"


def _env_keys(project: Path) -> set[str]:
    lines = (project / ".env.example").read_text().splitlines()
    return {line.split("=", 1)[0] for line in lines if line and not line.startswith("#")}


def _settings_fields(project: Path) -> set[str]:
    module = ast.parse((project / "src/config/settings.py").read_text())
    settings = next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == "Settings")
    return {
        statement.target.id
        for statement in settings.body
        if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name)
    }


@pytest.mark.parametrize("example", [False, True], ids=["plain", "example"])
@pytest.mark.parametrize("options", EXTENSIONS)
def test_env_example_lists_exactly_the_settings_generated_code_reads(
    tmp_path: Path, options: dict[str, str], example: bool
) -> None:
    project = _generate(tmp_path, example=example, **options)
    fields = _settings_fields(project)
    readers = "\n".join(
        path.read_text() for path in project.rglob("*.py") if path != project / "src/config/settings.py"
    )

    expected = {"service_name", "environment", "host", "port"}
    if options.get("database") == "sqlite":
        expected.add("sqlite_path")
    if options.get("database") == "mysql":
        expected.add("database_url")
    assert fields == expected
    assert _env_keys(project) == {field.upper() for field in fields}
    for field in fields:
        assert f".{field}" in readers, f"no generated code reads Settings.{field}"


def test_minimal_service_env_example_lists_what_its_server_reads(tmp_path: Path) -> None:
    project = _generate(tmp_path, framework="minimal")
    main = (project / "src/main.py").read_text()

    assert _env_keys(project) == {"HOST", "PORT"}
    assert 'os.environ.get("HOST"' in main and 'os.environ.get("PORT"' in main
    assert not (project / "migrations").exists()


@pytest.mark.parametrize("options", EXTENSIONS)
def test_service_without_example_has_only_a_health_route(tmp_path: Path, options: dict[str, str]) -> None:
    project = _generate(tmp_path, **options)
    ownership = json.loads((project / ".kickstart/scaffold.json").read_text())["ownership"]

    for sample in SAMPLE_FILES:
        assert not (project / sample).exists(), sample
        assert sample not in ownership
    assert (project / "src/model/__init__.py").read_text() == ""
    assert (project / "src/api/__init__.py").read_text() == ""
    assert "users" not in (project / "src/main.py").read_text()
    assert "users" not in (project / "src/routes/__init__.py").read_text()
    assert (project / "src/routes/health.py").is_file() and (project / "tests/test_smoke.py").is_file()
    assert (project / "migrations").exists() == (options.get("database") in ("sqlite", "mysql"))
    for path in project.rglob("*.py"):
        ast.parse(path.read_text())


@pytest.mark.parametrize("options", EXTENSIONS)
def test_example_adds_the_sample_users_code(tmp_path: Path, options: dict[str, str]) -> None:
    project = _generate(tmp_path, example=True, **options)

    for sample in SAMPLE_FILES:
        assert (project / sample).is_file(), sample
    assert "app.include_router(users_router)" in (project / "src/main.py").read_text()
    assert "UserService" in (project / "src/api/__init__.py").read_text()
    migration = (project / "migrations/001_initial.sql").read_text()
    owns_seed = options.get("database") in ("sqlite", "mysql")
    assert ("example_items" if owns_seed else "CREATE TABLE IF NOT EXISTS users") in migration


@pytest.mark.parametrize(
    ("language", "runtime", "framework", "profile"),
    [
        ("go", "container", None, "go/container/default"),
        ("rust", "container", None, "rust/container/default"),
        ("typescript", "container", None, "typescript/container/default"),
        ("cpp", "container", None, "cpp/container/default"),
        ("python", "container", "minimal", "python/container/minimal"),
        ("typescript", "cloudflare-workers", None, "typescript/cloudflare-workers/default"),
    ],
)
def test_example_is_refused_where_no_sample_code_exists(
    tmp_path: Path, language: str, runtime: str, framework: str | None, profile: str
) -> None:
    generator = ServiceGenerator(
        "unsupported", language, False, {}, root=str(tmp_path), runtime=runtime, framework=framework, example=True
    )

    with pytest.raises(
        UnsupportedOptionError, match=f"only available for python/container/fastapi services, not {profile}"
    ):
        generator.create()

    assert not (tmp_path / "unsupported").exists()
