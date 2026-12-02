"""Place a project relative to the nearest enclosing system root.

A project created inside one of a system's component slots, as recorded by the
system manifest's ``composition.child_manifest_globs``, is a system member: its
manifest records ``project.repo_layout: system-member``, the system root's make
targets and CI run it, and it gets no ``.github/`` directory, because GitHub
reads workflows and Dependabot configuration only at the repository root.

A project inside a system but outside its slots stays standalone, and so does a
system created inside another system: the outer root's discovery skips nested
systems. A system whose manifest still records the legacy validation sentence
was generated before members existed: its root runs no children, so projects
created in its slots stay standalone and keep their own CI. The root location
is never recorded; it is derived from the path.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

from src.generator.manifest_types import MANIFEST_PATH, ProjectKind
from src.generator.scaffold_contract import ScaffoldContract, load_parsed_manifest
from src.generator.template_plan import TemplatePlan
from src.utils.errors import ManifestShapeError, UnsupportedOptionError
from src.utils.logger import info

# GitHub reads this directory only at the repository root, so a member never gets one.
REPOSITORY_ROOT_ONLY_DIR = ".github/"

# Recorded by systems generated before roots ran their members (kickstart 0.4.6 and older).
LEGACY_SYSTEM_VALIDATION = (
    "System roots validate scaffold files only. Validate contained projects "
    "by reading child manifests and running their lifecycle commands."
)


@dataclass(frozen=True)
class EnclosingSystem:
    """The nearest ancestor directory whose manifest records a system."""

    root: Path
    name: str
    child_manifest_globs: tuple[str, ...]
    runs_members: bool = True

    def slot_path(self, project_dir: Path) -> str | None:
        """Return the project's path relative to the root when a child glob matches it."""
        relative = project_dir.resolve().relative_to(self.root)
        manifest_parts = (*relative.parts, *PurePosixPath(MANIFEST_PATH).parts)
        for pattern in self.child_manifest_globs:
            pattern_parts = PurePosixPath(pattern).parts
            if len(pattern_parts) == len(manifest_parts) and all(
                fnmatchcase(part, glob) for part, glob in zip(manifest_parts, pattern_parts)
            ):
                return relative.as_posix()
        return None

    def slots(self) -> str:
        """Describe the recorded slots for messages, for example ``services/*``."""
        suffix = f"/{MANIFEST_PATH}"
        return ", ".join(pattern.removesuffix(suffix) for pattern in self.child_manifest_globs)


@dataclass(frozen=True)
class SystemPlacement:
    """Whether a new project is a member of an enclosing system, and what to tell the user."""

    system: EnclosingSystem | None = None
    member: bool = False
    notice: str | None = None

    def contract(self, contract: ScaffoldContract) -> ScaffoldContract:
        """Record a member's place in its system instead of ``single-project``."""
        return replace(contract, repo_layout="system-member") if self.member else contract

    def template_plan(self, plan: TemplatePlan) -> TemplatePlan:
        """Drop files a member cannot use because GitHub reads them only at the repository root."""
        if not self.member:
            return plan
        kept = tuple(
            template for template in plan.templates if not template.target.startswith(REPOSITORY_ROOT_ONLY_DIR)
        )
        return replace(plan, templates=kept)


def enclosing_system(project_dir: Path) -> EnclosingSystem | None:
    """Return the nearest ancestor system; unreadable or non-system manifests are passed over."""
    for ancestor in project_dir.resolve().parents:
        manifest_file = ancestor / MANIFEST_PATH
        try:
            # Python before 3.14 raises instead of returning False for an unreadable directory.
            if not manifest_file.is_file():
                continue
            manifest = load_parsed_manifest(manifest_file)
        except (OSError, ManifestShapeError):
            continue
        project = manifest.get("project")
        composition = manifest.get("composition")
        if not isinstance(project, dict) or project.get("kind") != "system" or not isinstance(composition, dict):
            continue
        globs = composition.get("child_manifest_globs")
        recorded = globs if isinstance(globs, list) else []
        name = project.get("name")
        return EnclosingSystem(
            root=ancestor,
            name=name if isinstance(name, str) else ancestor.name,
            child_manifest_globs=tuple(glob for glob in recorded if isinstance(glob, str)),
            runs_members=composition.get("validation") != LEGACY_SYSTEM_VALIDATION,
        )
    return None


def system_placement(project_dir: Path, project_kind: ProjectKind) -> SystemPlacement:
    """Decide whether a project created at ``project_dir`` joins the nearest enclosing system."""
    system = enclosing_system(project_dir)
    if system is None:
        return SystemPlacement()
    name = project_dir.name
    slot_path = system.slot_path(project_dir)
    if slot_path is None:
        return SystemPlacement(
            system,
            notice=(
                f"'{name}' is inside system '{system.name}' but not in one of its component slots "
                f"({system.slots()}), so it is created as a standalone project."
            ),
        )
    if project_kind != "system" and not system.runs_members:
        return SystemPlacement(
            system,
            notice=(
                f"'{name}' is in a component slot of system '{system.name}' ({slot_path}), but that system's "
                "manifest records that its root validates scaffold files only, so the root would not run it. "
                "It is created as a standalone project with its own CI."
            ),
        )
    if project_kind == "system":
        return SystemPlacement(
            system,
            notice=(
                f"System '{name}' is inside system '{system.name}' at {slot_path}. Systems are not wired "
                "into another system: it is created standalone, and the outer root's make targets and CI skip it."
            ),
        )
    return SystemPlacement(
        system,
        member=True,
        notice=(
            f"Creating '{name}' as a member of system '{system.name}' at {slot_path}: the system root's "
            "make install/test/check/build and CI run it, so no .github/ is generated here."
        ),
    )


def place_project(project_dir: Path, project_kind: ProjectKind, *, gh: bool) -> SystemPlacement:
    """Detect the enclosing system, refuse --gh for a member and report the placement."""
    placement = system_placement(project_dir, project_kind)
    if placement.member and gh and placement.system is not None:
        raise UnsupportedOptionError(
            f"--gh does not apply to a project created inside system '{placement.system.name}': "
            "the system root owns the GitHub repository. Create the repository for the system instead."
        )
    if placement.notice is not None:
        info(placement.notice)
    return placement


def recorded_member_system(project_dir: Path) -> EnclosingSystem | None:
    """Return the system root that lists a recorded member's directory, if any.

    Callers use this only after the project's own manifest records
    ``repo_layout: system-member``.
    """
    system = enclosing_system(project_dir)
    if system is None or system.slot_path(project_dir) is None:
        return None
    return system


def records_system_member(project_dir: Path) -> bool:
    """Return True when the project's manifest records ``repo_layout: system-member``."""
    try:
        manifest = load_parsed_manifest(project_dir / MANIFEST_PATH)
    except ManifestShapeError:
        return False
    project = manifest.get("project")
    return isinstance(project, dict) and project.get("repo_layout") == "system-member"
