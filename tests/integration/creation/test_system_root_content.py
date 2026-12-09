"""A system root holds only what its profile generates and targets that run something."""

import json
import re
from pathlib import Path

import pytest
import yaml

from src.api import create_system

PROFILES = [
    pytest.param({}, id="kubernetes-multi"),
    pytest.param({"cloud": "none"}, id="kubernetes-cloud-none"),
    pytest.param({"runtime": "local"}, id="local"),
    pytest.param({"runtime": "local", "workspace_tooling": "bun-turbo"}, id="local-bun-turbo"),
    pytest.param({"cloud": "cloudflare", "runtime": "cloudflare-workers"}, id="cloudflare-workers"),
    pytest.param({"cloud": "aws", "runtime": "hybrid", "helm": True}, id="hybrid-helm"),
]
PLACEHOLDER_STORES = re.compile(r"postgres|redis", re.IGNORECASE)
TARGET = re.compile(r"^([A-Za-z0-9_.-]+):(?![=])(.*)$")


def _generate(root: Path, **options: str | bool) -> Path:
    create_system("platform", False, {}, root=str(root), **options)
    return root / "platform"


def _make_targets(makefile: str) -> dict[str, tuple[str, list[str]]]:
    """Map each rule to its prerequisites and recipe lines."""
    targets: dict[str, tuple[str, list[str]]] = {}
    current: str | None = None
    for line in makefile.splitlines():
        if line.startswith("\t") and current is not None:
            targets[current][1].append(line.strip())
            continue
        match = TARGET.match(line)
        current = match.group(1) if match and match.group(1) != ".PHONY" else None
        if current is not None and match is not None:
            targets[current] = (match.group(2).strip(), [])
    return targets


def _only_prints(recipe: list[str]) -> bool:
    commands = [line.lstrip("@") for line in recipe]
    return all(command.startswith(("echo ", "$(call log,")) for command in commands)


@pytest.mark.parametrize("options", PROFILES)
def test_compose_file_declares_no_placeholder_services(tmp_path: Path, options: dict[str, str | bool]) -> None:
    project = _generate(tmp_path, **options)
    compose_text = (project / "infra/docker/docker-compose.yml").read_text()
    compose = yaml.safe_load(compose_text)

    assert compose == {"name": "platform", "services": {}}
    assert "context: ../../services/api" in compose_text
    assert not PLACEHOLDER_STORES.search(compose_text)
    assert json.loads((project / ".kickstart/scaffold.json").read_text())["artifacts"]["local"] == "compose"


@pytest.mark.parametrize("options", PROFILES)
def test_system_docs_name_no_store_the_system_was_not_generated_with(
    tmp_path: Path, options: dict[str, str | bool]
) -> None:
    project = _generate(tmp_path, **options)
    ownership = json.loads((project / ".kickstart/scaffold.json").read_text())["ownership"]

    assert not (project / "data").exists()
    assert not any(path.startswith("data/") for path in ownership)
    for doc in (
        "README.md",
        "docs/architecture/README.md",
        "docs/architecture/context.md",
        "docs/data/README.md",
        "docs/decisions/0001-stack-profile.md",
    ):
        text = (project / doc).read_text()
        assert "data/postgres" not in text, doc
        assert "PostgreSQL" not in text and "Redis" not in text, doc
    context = (project / "docs/architecture/context.md").read_text()
    assert "classDef db" not in context and "classDef cache" not in context


@pytest.mark.parametrize("options", PROFILES)
def test_every_root_make_target_runs_a_command(tmp_path: Path, options: dict[str, str | bool]) -> None:
    project = _generate(tmp_path, **options)
    targets = _make_targets((project / "Makefile").read_text())

    assert "dev" not in targets
    for name, (prerequisites, recipe) in targets.items():
        assert prerequisites or recipe, f"{name} does nothing"
        assert not (recipe and _only_prints(recipe)), f"{name} only prints: {recipe}"

    package = project / "package.json"
    if package.exists():
        for script, command in json.loads(package.read_text())["scripts"].items():
            if command.startswith("make "):
                assert command.split()[1] in targets, f"package.json script {script} runs a missing target"
