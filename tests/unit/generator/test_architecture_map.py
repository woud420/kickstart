"""The architecture README is either verifiably current or owned by the project (ENG-949).

The fence holds only manifest-derived content and is byte-compared; the layout
list below it is seeded once and project-owned. These tests generate real trees
in-process for every kind and system profile the stack registry enumerates.
"""

import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from src.generator.adoption import inspect_repo
from src.generator.docs_plan import inspect_docs
from src.generator.drift import inspect_drift
from src.generator.frontend import FrontendGenerator
from src.generator.layouts import ARCHITECTURE_LAYOUT_OWNERSHIP
from src.generator.lib import CLIGenerator, LibraryGenerator
from src.generator.markers import end_marker
from src.generator.ownership_check import inspect_ownership
from src.generator.service import ServiceGenerator
from src.generator.system import SystemGenerator
from src.stack.profile import stack_registry

ARCHITECTURE = "docs/architecture/README.md"
END = end_marker("architecture-readme") + "\n"
# A backticked token containing a slash names a repository path.
_PATH_TOKEN = re.compile(r"`([^`\s]*/[^`\s]*)`")


@dataclass(frozen=True)
class Case:
    slug: str
    name: str
    create: Callable[[Path], None]


def _service(language: str, runtime: str) -> Case:
    name = f"svc-{language}-{runtime}"
    return Case(name, name, lambda root: ServiceGenerator(name, language, False, {}, root=str(root), runtime=runtime).create())


def _package(kind: str, language: str) -> Case:
    name = f"{kind}-{language}"
    generator = CLIGenerator if kind == "cli" else LibraryGenerator
    return Case(name, name, lambda root: generator(name, language, False, {}, root=str(root)).create())


def _system(slug: str, **options: str | bool) -> Case:
    name = f"sys-{slug}"
    return Case(name, name, lambda root: SystemGenerator(name, False, {}, root=str(root), **options).create())


def _cases() -> list[Case]:
    cases = [
        _service(language, runtime)
        for runtime, profile in stack_registry.service_runtimes.items()
        for language in profile.service_languages
    ]
    cases.append(Case("frontend", "web", lambda root: FrontendGenerator("web", False, {}, root=str(root)).create()))
    for language, profile in stack_registry.languages.items():
        if profile.library:
            cases.append(_package("library", language))
        if profile.cli:
            cases.append(_package("cli", language))
    cases.extend(
        _system(f"{runtime}-{cloud}", runtime=runtime, cloud=cloud)
        for runtime, profile in stack_registry.system_runtimes.items()
        # A local-only runtime has no provider targets and refuses a named cloud.
        for cloud in (("none",) if profile.local_only else stack_registry.clouds)
    )
    cases.extend(_system(f"knowledge-{knowledge}", knowledge=knowledge) for knowledge in stack_registry.knowledge)
    cases.extend(_system(f"tooling-{tooling}", workspace_tooling=tooling) for tooling in stack_registry.workspace_tooling)
    cases.append(_system("helm", helm=True))
    return cases


CASES = _cases()


def _missing_paths(root: Path) -> list[str]:
    text = (root / ARCHITECTURE).read_text(encoding="utf-8")
    return [token for token in _PATH_TOKEN.findall(text) if not (root / token.rstrip("/")).exists()]


def _all_clean(root: Path) -> bool:
    return (
        inspect_docs(root).in_sync
        and inspect_ownership(root).in_sync
        and inspect_drift(root).in_sync
        and inspect_repo(root).complete
    )


def _generate_system(tmp_path: Path) -> Path:
    SystemGenerator("demo-sys", False, {}, root=str(tmp_path), cloud="none").create()
    return tmp_path / "demo-sys"


@pytest.mark.parametrize("case", CASES, ids=[case.slug for case in CASES])
def test_fresh_architecture_readme_names_only_existing_paths(case: Case, tmp_path: Path) -> None:
    case.create(tmp_path)
    root = tmp_path / case.name

    assert _missing_paths(root) == []
    text = (root / ARCHITECTURE).read_text(encoding="utf-8")
    fenced, _, owned = text.partition(END)
    assert "## Layout" not in fenced
    assert owned.startswith(f"\n## Layout\n\n{ARCHITECTURE_LAYOUT_OWNERSHIP}\n")
    assert _all_clean(root)


def _remove_and_update_owned_list(root: Path, removed: tuple[str, ...]) -> None:
    for directory in removed:
        shutil.rmtree(root / directory)

    # Nothing kickstart owns names the removed directories; only the project's list is stale.
    stale = _missing_paths(root)
    assert stale and all(token.startswith(removed) for token in stale)
    fenced = (root / ARCHITECTURE).read_text(encoding="utf-8").partition(END)[0]
    assert not any(directory in fenced for directory in removed)

    # The documented step: edit the project-owned list below the fence.
    readme = root / ARCHITECTURE
    kept = [line for line in readme.read_text(encoding="utf-8").splitlines(keepends=True)
            if not any(f"`{directory}" in line for directory in removed)]
    readme.write_text("".join(kept), encoding="utf-8")
    assert _missing_paths(root) == []


def test_removed_directories_leave_the_repo_clean_once_the_owned_list_is_updated(tmp_path: Path) -> None:
    root = _generate_system(tmp_path)

    _remove_and_update_owned_list(root, ("libs", "tools"))

    assert _all_clean(root)


def test_removing_a_directory_a_recorded_fact_names_leaves_only_that_fact_unsupported(tmp_path: Path) -> None:
    root = _generate_system(tmp_path)

    _remove_and_update_owned_list(root, ("infra/terraform",))

    # The map is clean; what remains is the manifest still recording Terraform.
    assert inspect_docs(root).in_sync and inspect_ownership(root).in_sync
    drift = inspect_drift(root)
    assert all(entry.ok for entry in drift.entries)
    assert [(fact.fact, fact.value) for fact in drift.facts if not fact.ok] == [("artifacts.iac", "terraform")]


def _pre_change_readme(fresh: str) -> str:
    """Rebuild a README the way kickstart wrote it before the layout list left the fence.

    Same title, intro, capabilities and Start Here; the Layout section (without
    the ownership line) sat between the intro and the first fenced section, and
    a system's entrypoint line pointed at `src/`.
    """
    fenced, _, owned = fresh.partition(END)
    layout = owned.lstrip("\n").replace(f"{ARCHITECTURE_LAYOUT_OWNERSHIP}\n\n", "")
    split = fenced.index("\n## ") + 1
    old = fenced[:split] + layout + "\n" + fenced[split:]
    old = re.sub(r"^- Entrypoint: none at the system root\..*$", "- Entrypoint: see `src/`", old, flags=re.M)
    return old + END


def _apply_expected_side(text: str, diff: str) -> str:
    """Make the fence read as the plan diff's expected side (`-` lines replace `+` lines)."""
    lines = [line for line in diff.splitlines() if not line.startswith(("---", "+++", "@@"))]
    removed = [line[1:] for line in lines if line.startswith("-")]
    added = [line[1:] for line in lines if line.startswith("+")]
    assert len(removed) == len(added)
    for expected, actual in zip(removed, added, strict=True):
        text = text.replace(f"{actual}\n", f"{expected}\n", 1)
    return text


def test_pre_change_system_readme_follows_the_one_time_step_to_clean(tmp_path: Path) -> None:
    root = _generate_system(tmp_path)
    readme = root / ARCHITECTURE
    readme.write_text(_pre_change_readme(readme.read_text(encoding="utf-8")), encoding="utf-8")

    drift = next(e for e in inspect_docs(root).entries if e.artifact_id == "architecture-readme")
    assert drift.status == "content-drift"
    assert "+## Layout" in drift.diff and "+- Entrypoint: see `src/`" in drift.diff
    assert not inspect_drift(root).in_sync and not inspect_repo(root).complete

    # Step 1: move the Layout section below the end marker.
    text = readme.read_text(encoding="utf-8")
    start = text.index("## Layout\n")
    end = text.index("\n## ", start) + 1
    layout = text[start:end]
    text = text[:start] + text[end:] + "\n" + layout.rstrip("\n") + "\n"
    readme.write_text(text, encoding="utf-8")

    # Step 2: what remains of the diff is the standard's own change; take its expected side.
    remaining = next(e for e in inspect_docs(root).entries if e.artifact_id == "architecture-readme")
    assert remaining.status == "content-drift"
    assert "Layout" not in remaining.diff
    readme.write_text(_apply_expected_side(text, remaining.diff), encoding="utf-8")

    assert _all_clean(root)
    # From then on the list is the project's: removing a directory needs only a list edit.
    shutil.rmtree(root / "tools")
    readme.write_text(readme.read_text(encoding="utf-8").replace("- `tools/` — automation and internal CLIs\n", ""))
    assert _missing_paths(root) == []
    assert _all_clean(root)
