"""One Makefile template per language renders each project kind's `dev` target and labels."""

import re
from pathlib import Path

import pytest

from src.api import create_cli, create_lib, create_service
from src.generator.base import BaseGenerator

TEMPLATE_ROOT = Path(__file__).parents[4] / "src" / "templates"
LIBRARY_LANGUAGES = ("python", "rust")
MAKEFILE_LANGUAGES = ("python", "rust", "typescript")
TARGET = re.compile(r"^([a-z][a-z-]*):", re.MULTILINE)
MAKE_COMMAND = re.compile(r"(?:^|`)make ([a-z][a-z-]*)", re.MULTILINE)


def _targets(makefile: str) -> set[str]:
    return set(TARGET.findall(makefile))


def _phony(makefile: str) -> set[str]:
    return set(makefile.splitlines()[0].removeprefix(".PHONY:").split())


def _library(tmp_path: Path, language: str) -> Path:
    create_lib("demo", language, False, {}, root=str(tmp_path))
    return tmp_path / "demo"


@pytest.mark.parametrize("language", LIBRARY_LANGUAGES)
def test_library_makefile_has_no_dev_target_and_names_the_library(tmp_path: Path, language: str) -> None:
    makefile = (_library(tmp_path, language) / "Makefile").read_text()

    assert _phony(makefile) == _targets(makefile)
    assert "dev" not in _targets(makefile)
    assert f"Building {language.title()} library" in makefile
    assert "service" not in makefile


@pytest.mark.parametrize("language", LIBRARY_LANGUAGES)
def test_library_docs_name_only_existing_make_targets(tmp_path: Path, language: str) -> None:
    project = _library(tmp_path, language)
    documented = {
        verb
        for doc in project.rglob("*.md")
        for verb in MAKE_COMMAND.findall(doc.read_text())
    }

    assert "check" in documented
    assert documented - _targets((project / "Makefile").read_text()) == set()


@pytest.mark.parametrize("language", MAKEFILE_LANGUAGES)
def test_empty_dev_command_drops_dev_in_every_language(tmp_path: Path, language: str) -> None:
    generator = BaseGenerator("demo", {}, root=str(tmp_path))
    assert generator.write_template("Makefile", f"{language}/Makefile.tpl", kind_label="library", dev_command="")
    rendered = (tmp_path / "demo" / "Makefile").read_text()

    assert "dev" not in _phony(rendered) | _targets(rendered)
    assert {"install", "test", "check", "build"} <= _targets(rendered)


@pytest.mark.parametrize(
    ("language", "recipe"),
    [
        ("python", "dev: install\n\t@$(call log,Running Python CLI)\n\t@$(POETRY_RUN) python -m src.main check\n"),
        ("rust", "dev: install\n\t@$(call log,Running Rust CLI)\n\t@cargo run -- check\n"),
        ("typescript", "dev: install\n\t@$(call log,Running TypeScript CLI)\n\t@$(BUN_ENV) $(BUN) run dev\n"),
    ],
)
def test_cli_dev_target_runs_the_sample_command(tmp_path: Path, language: str, recipe: str) -> None:
    create_cli("demo", language, False, {}, root=str(tmp_path))
    makefile = (tmp_path / "demo" / "Makefile").read_text()

    assert f"\n\n{recipe}\n" in makefile
    assert "dev" in _phony(makefile)
    assert "service" not in makefile


@pytest.mark.parametrize(
    ("language", "recipe"),
    [
        ("python", "dev: install\n\t@$(call log,Running Python service)\n\t@$(POETRY_RUN) python -m src.main\n"),
        ("rust", "dev: install\n\t@$(call log,Running Rust service)\n\t@cargo run\n"),
        ("typescript", "dev:\n\t@$(call log,Starting TypeScript dev server)\n\t@$(BUN_ENV) $(BUN) run dev\n"),
    ],
)
def test_service_dev_target_starts_the_service(tmp_path: Path, language: str, recipe: str) -> None:
    create_service("demo", language, False, {}, root=str(tmp_path))
    makefile = (tmp_path / "demo" / "Makefile").read_text()

    assert f"\n\n{recipe}\n" in makefile
    assert {"dev", "docker-build"} <= _phony(makefile)


@pytest.mark.parametrize("language", MAKEFILE_LANGUAGES)
def test_each_language_has_one_makefile_template(language: str) -> None:
    assert (TEMPLATE_ROOT / language / "Makefile.tpl").is_file()
    assert not (TEMPLATE_ROOT / "cli" / language / "Makefile.tpl").exists()
