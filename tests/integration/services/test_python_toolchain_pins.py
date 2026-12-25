"""Generated Python projects declare dependencies once and agree on toolchain pins."""

import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from src.generator.lib import CLIGenerator, LibraryGenerator
from src.generator.service import ServiceGenerator
from src.stack.toolchain_versions import (
    POETRY_VERSION,
    PYTHON_DOCKER_TAG,
    PYTHON_MATRIX,
    PYTHON_MIN_VERSION,
    PYTHON_REQUIRES,
)

DEV_TOOLS = {"pytest", "ruff", "mypy"}


def _service(**options: str) -> Callable[[Path], Path]:
    def create(root: Path) -> Path:
        ServiceGenerator("svc", "python", False, {}, root=str(root), **options).create()
        return root / "svc"

    return create


def _library(root: Path) -> Path:
    LibraryGenerator("pkg", "python", False, {}, root=str(root)).create()
    return root / "pkg"


def _cli(root: Path) -> Path:
    CLIGenerator("tool", "python", False, {}, root=str(root)).create()
    return root / "tool"


SCAFFOLDS = (
    pytest.param(_service(), id="service-fastapi"),
    pytest.param(_service(database="postgres", cache="redis", auth="jwt"), id="service-extensions"),
    pytest.param(_service(framework="minimal"), id="service-minimal"),
    pytest.param(_library, id="lib"),
    pytest.param(_cli, id="cli"),
)


@pytest.mark.parametrize("create", SCAFFOLDS)
def test_pyproject_is_the_only_dependency_declaration(tmp_path: Path, create: Callable[[Path], Path]) -> None:
    project = create(tmp_path)
    pyproject = tomllib.loads((project / "pyproject.toml").read_text())
    poetry = pyproject["tool"]["poetry"]

    assert not (project / "requirements.txt").exists()
    assert poetry["dependencies"]["python"] == PYTHON_REQUIRES
    assert not DEV_TOOLS & poetry["dependencies"].keys()
    assert poetry["group"]["dev"]["dependencies"].keys() >= DEV_TOOLS
    assert pyproject["tool"]["mypy"]["python_version"] == PYTHON_MIN_VERSION
    assert pyproject["tool"]["ruff"]["target-version"] == "py" + PYTHON_MIN_VERSION.replace(".", "")


@pytest.mark.parametrize("create", SCAFFOLDS)
def test_ci_matrix_and_poetry_pin_match_the_toolchain_registry(tmp_path: Path, create: Callable[[Path], Path]) -> None:
    workflow = yaml.safe_load((create(tmp_path) / ".github/workflows/ci.yml").read_text())
    steps = workflow["jobs"]["check"]["steps"]

    assert workflow["jobs"]["check"]["strategy"]["matrix"]["python-version"] == list(PYTHON_MATRIX)
    assert f'pipx install "poetry=={POETRY_VERSION}"' in [step.get("run") for step in steps]


@pytest.mark.parametrize("options", [{}, {"database": "postgres", "cache": "redis", "auth": "jwt"}])
def test_service_image_installs_only_the_main_group(tmp_path: Path, options: dict[str, str]) -> None:
    dockerfile = (_service(**options)(tmp_path) / "Dockerfile").read_text()

    assert dockerfile.count(f"FROM python:{PYTHON_DOCKER_TAG} AS") == 2
    assert f"POETRY_VERSION={POETRY_VERSION}" in dockerfile
    assert "requirements" not in dockerfile and "pip install -r" not in dockerfile
    assert "poetry install --only main" in dockerfile
