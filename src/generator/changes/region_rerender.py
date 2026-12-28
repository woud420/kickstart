"""Re-render kickstart-managed fenced regions to the current standard (`kickstart adopt [--apply]`).

When the standard render of a managed doc changes, every existing repository
reports `content-drift` for it. This module is the remedy
(``docs/decisions/managed-region-rerender.md``): every managed region in scope
whose fenced content differs from ``managed_docs_projections`` is replaced
whole inside the fence it already has. Without ``--apply`` it only plans.

- Scope starts from the one ``kickstart amend`` and ``adopt --check`` use: with
  recorded ownership, only docs recorded as managed regions; with unrecorded
  ownership (a migrated manifest), every managed doc that predates ownership
  records, plus a doc in ``DOCS_ADDED_AFTER_OWNERSHIP`` while its file carries
  kickstart's fence for it.
- A managed doc that is missing, unfenced, malformed or unreadable, or one
  to create whose path is blocked, is left alone and reported. Every other
  region is still re-rendered.
- Nothing outside a fence is written, with two named exceptions:
  ``carry_layout_over``, for an architecture README whose fence still holds the
  `## Layout` list kickstart wrote there before the list moved out of the
  fence; and a doc in ``DOCS_ADDED_AFTER_OWNERSHIP`` that no ownership record
  covers and nothing occupies, which is created as generation writes it and,
  when the manifest records ownership, recorded in the map
  (``docs/decisions/adopt-creates-added-docs.md``). The created docs and the
  manifest are written as one unit.
- Writes use the snapshot-guarded replacement ``migrate`` and ``amend`` use.
"""

from __future__ import annotations

import copy
import difflib
import json
import os
import re
import stat
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import Literal, cast

from src.generator.changes.guarded_write import (
    FileSnapshot,
    check_snapshot,
    manifest_path,
    replace_snapshot,
    snapshot_file,
)
from src.generator.changes.manifest_amend import plan_region
from src.generator.inspection.docs_plan import DocsPlanTargetError, candidate_profiles, managed_scope
from src.generator.managed_docs.markers import find_fenced_region, replace_fenced_region
from src.generator.managed_docs.projections import DocsProjection, ProjectionProfile, managed_docs_projections
from src.generator.manifest.managed_artifacts import ARCHITECTURE_ARTIFACT, DOCS_ADDED_AFTER_OWNERSHIP
from src.generator.manifest.manifest_types import ParsedManifest
from src.generator.manifest.scaffold_contract import (
    MANIFEST_PATH,
    ScaffoldContract,
    manifest_project_name,
    parse_manifest_text,
)
from src.generator.planning.layouts import ARCHITECTURE_LAYOUT_OWNERSHIP
from src.utils.errors import GuardedWriteError, ManifestShapeError, MarkerError, RegionRerenderError
from src.utils.types import JsonValue

RerenderAction = Literal[
    "rerender",
    "rerendered",
    "create",
    "created",
    "current",
    "not-managed",
    "missing",
    "unfenced",
    "malformed-markers",
    "unreadable",
    "blocked",
]
FINDING_ACTIONS: frozenset[RerenderAction] = frozenset(
    {"missing", "unfenced", "malformed-markers", "unreadable", "blocked"}
)
WRITE_ACTIONS: frozenset[RerenderAction] = frozenset({"rerender", "rerendered", "create", "created"})

LAYOUT_HEADING = "## Layout"
_SECTION_HEADING = re.compile(r"#{1,2}[ \t]")
_TEMP_PREFIX = ".kickstart-adopt-"


@dataclass(frozen=True)
class LayoutCarryOver:
    """The legacy `## Layout` section found inside the architecture README's fence.

    ``entries`` is the section's content below its heading, unchanged. ``moved``
    is False when the project already keeps a `## Layout` section below the
    fence, so the fenced copy is dropped instead of adding a second one.
    """

    entries: str
    moved: bool

    @property
    def detail(self) -> str:
        if self.moved:
            return "moves the fenced Layout list below the fence, unchanged"
        return "drops the fenced Layout list: a Layout section already exists below the fence"


@dataclass(frozen=True)
class RerenderEntry:
    """What the command does with one managed doc."""

    artifact_id: str
    target: str
    action: RerenderAction
    detail: str = ""
    diff: str = ""
    snapshot: FileSnapshot | None = field(default=None, repr=False)
    content: bytes | None = field(default=None, repr=False)

    @property
    def finding(self) -> bool:
        """A managed doc this command leaves for the project: missing, unfenced, malformed, unreadable or blocked."""
        return self.action in FINDING_ACTIONS


@dataclass(frozen=True)
class ManifestUpdate:
    """The manifest as planned, and its new bytes with an ownership entry for every doc the run creates."""

    snapshot: FileSnapshot
    content: bytes = field(repr=False)


@dataclass(frozen=True)
class RerenderReport:
    """One entry per managed doc, planned (dry run) or after ``apply_rerender``.

    Every plan holds the manifest snapshot that authorized it. When the plan
    records newly created docs, the update carries that same snapshot.
    """

    root: Path
    entries: tuple[RerenderEntry, ...]
    manifest_plan: FileSnapshot | ManifestUpdate = field(repr=False)
    applied: bool = False

    @property
    def manifest(self) -> ManifestUpdate | None:
        return self.manifest_plan if isinstance(self.manifest_plan, ManifestUpdate) else None

    @property
    def manifest_snapshot(self) -> FileSnapshot:
        return self.manifest_plan.snapshot if isinstance(self.manifest_plan, ManifestUpdate) else self.manifest_plan

    def check_manifest(self) -> None:
        """Verify that this plan still has permission to write."""
        # A symlinked .kickstart directory can still point to the original file.
        try:
            manifest_path(self.root)
        except GuardedWriteError as error:
            raise GuardedWriteError(f"{error}; make a new plan") from error
        check_snapshot(self.manifest_snapshot)

    @property
    def writes(self) -> tuple[str, ...]:
        """Files the dry run would write, or the apply wrote: docs in report order, then the manifest."""
        docs = tuple(entry.target for entry in self.entries if entry.action in WRITE_ACTIONS)
        return docs if self.manifest is None else (*docs, MANIFEST_PATH)

    @property
    def findings(self) -> tuple[RerenderEntry, ...]:
        return tuple(entry for entry in self.entries if entry.finding)

    @property
    def complete(self) -> bool:
        """True when nothing is left for managed docs once the planned regions are written."""
        return not self.findings

    def to_json(self) -> str:
        payload: dict[str, JsonValue] = {
            "root": str(self.root),
            "mode": "apply" if self.applied else "dry-run",
            "complete": self.complete,
            "writes": list(self.writes),
            "entries": [
                {
                    "artifact": entry.artifact_id,
                    "target": entry.target,
                    "action": entry.action,
                    "detail": entry.detail,
                    "diff": entry.diff,
                }
                for entry in self.entries
            ],
        }
        return json.dumps(payload, indent=2) + "\n"


def plan_rerender(root: Path) -> RerenderReport:
    """Plan re-rendering every managed region in scope to the current standard, read-only."""
    if not root.is_dir():
        raise RegionRerenderError(f"adopt target '{root}' is not an existing directory")
    resolved = root.resolve()
    snapshot, manifest, contract, project_name = _manifest_inputs(resolved)
    scope = managed_scope(contract)
    recorded = None if contract.ownership is None else frozenset(record.path for record in contract.ownership)
    projections = managed_docs_projections(contract, project_name, _docs_profile(contract))
    entries = tuple(_plan_entry(resolved, projection, scope, recorded) for projection in projections)
    created = tuple(entry for entry in entries if entry.action == "create")
    report = RerenderReport(resolved, entries, snapshot)
    if created and recorded is not None:
        try:
            report.check_manifest()
        except GuardedWriteError as error:
            raise RegionRerenderError(f"{MANIFEST_PATH} changed while planning; make a new plan") from error
        return replace(report, manifest_plan=_record_created(snapshot, manifest, created))
    return report


def apply_rerender(report: RerenderReport) -> RerenderReport:
    """Write every planned region, then create and record the planned docs, and return what was written.

    Every snapshot and every path to create is checked before the first write,
    so a file changed or added since planning writes nothing. Each replacement
    and creation rechecks the manifest. If one fails partway, the regions
    already written hold the standard render. The created docs and their
    manifest are one unit, written after the regions. When any part fails,
    the docs and directories this run created are removed.
    """
    created = tuple(entry for entry in report.entries if entry.action == "create")
    pending = tuple(_pending_write(entry) for entry in report.entries if entry.action == "rerender")
    results: dict[str, Literal["applied", "unchanged"]] = {}
    try:
        for snapshot, content in pending:
            if snapshot.path.read_bytes() != content:
                check_snapshot(snapshot)
        if created or pending:
            _check_before_writes(report, created)
        for snapshot, content in pending:
            results[snapshot.target] = replace_snapshot(
                snapshot, content, temp_prefix=_TEMP_PREFIX, before_replace=report.check_manifest
            )
    except (GuardedWriteError, OSError) as error:
        written = [target for target, result in results.items() if result == "applied"]
        state = (
            f"; already re-rendered {', '.join(written)}, so rerun the command to finish"
            if written
            else "; no file was changed"
        )
        raise RegionRerenderError(f"cannot re-render managed regions: {error}{state}") from error
    if created:
        rerendered = [target for target, result in results.items() if result == "applied"]
        _create_and_record(report, created, rerendered)
    recorded = report.manifest is not None
    entries = tuple(_applied(entry, results.get(entry.target), recorded) for entry in report.entries)
    return replace(report, entries=entries, applied=True)


def carry_layout_over(text: str, body: str) -> tuple[str, LayoutCarryOver | None]:
    """Replace the architecture README's fence with ``body`` without destroying a fenced Layout list.

    Before the list moved out of the fence (``docs/decisions/architecture-map-ownership.md``)
    kickstart wrote the `## Layout` section inside it. When the fence still holds
    that section, its content below the heading moves, unchanged and in order,
    to directly below the `kickstart:end` marker under the ownership note
    generation writes, unless a `## Layout` section already exists below the
    fence. Every other byte outside the fence stays as it was.
    """
    region = find_fenced_region(text, ARCHITECTURE_ARTIFACT.id)
    if region is None:
        raise MarkerError(f"no kickstart fence for '{ARCHITECTURE_ARTIFACT.id}' to replace")
    updated = replace_fenced_region(text, ARCHITECTURE_ARTIFACT.id, body)
    entries = _fenced_layout_entries(region.inner)
    if entries is None:
        return updated, None
    tail = text[region.inner_end :]
    head = updated[: len(updated) - len(tail)]
    newline = tail.find("\n")
    marker, below = (tail, "") if newline == -1 else (tail[: newline + 1], tail[newline + 1 :])
    if any(line.rstrip() == LAYOUT_HEADING for line in below.splitlines()):
        return updated, LayoutCarryOver(entries, moved=False)
    lead = "" if marker.endswith("\n") else "\n"
    section = f"{lead}\n{LAYOUT_HEADING}\n\n{ARCHITECTURE_LAYOUT_OWNERSHIP}\n\n{entries}"
    return head + marker + section + below, LayoutCarryOver(entries, moved=True)


def _fenced_layout_entries(inner: str) -> str | None:
    """Return the fenced `## Layout` section's content below its heading, or None when there is none."""
    lines = inner.splitlines(keepends=True)
    start = next((index for index, line in enumerate(lines) if line.rstrip() == LAYOUT_HEADING), None)
    if start is None:
        return None
    end = next((index for index in range(start + 1, len(lines)) if _SECTION_HEADING.match(lines[index])), len(lines))
    section = "".join(lines[start + 1 : end]).strip("\n")
    return f"{section}\n" if section.strip() else None


def _manifest_inputs(root: Path) -> tuple[FileSnapshot, ParsedManifest, ScaffoldContract, str]:
    path = root / MANIFEST_PATH
    if not path.is_file():
        raise RegionRerenderError(
            f"{MANIFEST_PATH} is missing or not a file; re-rendering managed regions needs a valid manifest "
            "(`kickstart adopt --check` reports on a repository without one)"
        )
    try:
        snapshot = snapshot_file(manifest_path(root), MANIFEST_PATH)
        parsed = parse_manifest_text(snapshot.content.decode("utf-8"))
        return snapshot, parsed, ScaffoldContract.from_manifest(parsed), manifest_project_name(parsed)
    except (GuardedWriteError, UnicodeDecodeError, ManifestShapeError) as error:
        raise RegionRerenderError(f"re-rendering managed regions needs a valid {MANIFEST_PATH}: {error}") from error


def _docs_profile(contract: ScaffoldContract) -> ProjectionProfile:
    try:
        profiles = candidate_profiles(contract)
    except DocsPlanTargetError as error:
        raise RegionRerenderError(str(error)) from error
    if len(profiles) != 1:
        raise RegionRerenderError(
            "the manifest records a Worker without project.language, so no single docs profile can be rendered; "
            "record the language with `kickstart migrate --language`"
        )
    return profiles[0]


def _plan_entry(
    root: Path, projection: DocsProjection, scope: frozenset[str], recorded: frozenset[str] | None
) -> RerenderEntry:
    unlisted = projection.id in DOCS_ADDED_AFTER_OWNERSHIP and (recorded is None or projection.target not in recorded)
    if unlisted:
        creation = _plan_creation(root, projection, record=recorded is not None)
        if creation is not None:
            return creation
    region = plan_region(root, projection, scope)
    if unlisted and recorded is None:
        fenced = plan_region(root, projection, scope | {projection.id})
        if fenced.status in ("current", "rerender"):
            region = fenced
    if region.status == "current":
        return RerenderEntry(projection.id, projection.target, "current")
    if region.status != "rerender":
        return RerenderEntry(projection.id, projection.target, region.status, region.detail)
    assert region.snapshot is not None and region.content is not None
    content, detail = region.content, ""
    if projection.id == ARCHITECTURE_ARTIFACT.id:
        text, carried = carry_layout_over(region.snapshot.content.decode("utf-8"), projection.body)
        if carried is not None:
            content, detail = text.encode("utf-8"), carried.detail
    diff = _diff(projection.target, region.snapshot.content, content)
    return RerenderEntry(projection.id, projection.target, "rerender", detail, diff, region.snapshot, content)


def _plan_creation(root: Path, projection: DocsProjection, *, record: bool) -> RerenderEntry | None:
    """Plan creating a doc no ownership record covers; None when something already occupies its path."""
    blocker = _blocker(root, projection.target)
    if blocker is not None:
        return RerenderEntry(projection.id, projection.target, "blocked", blocker)
    if os.path.lexists(root / projection.target):
        return None
    content = projection.content.encode("utf-8")
    recording = (
        f"--apply also records it as {projection.id} in {MANIFEST_PATH}"
        if record
        else f"{MANIFEST_PATH} records no ownership, so --apply creates it without recording it"
    )
    detail = f"new to the standard; {recording}"
    diff = _diff(projection.target, b"", content)
    return RerenderEntry(projection.id, projection.target, "create", detail, diff, content=content)


def _blocker(root: Path, target: str) -> str | None:
    """Why ``target`` cannot be checked or created: a parent is a symlink or not a directory, or a lookup failed.

    Parents are checked from the root down, so nothing is looked up through a
    symlinked directory.
    """
    for parent in reversed(PurePosixPath(target).parents[:-1]):
        try:
            mode = (root / parent).lstat().st_mode
        except FileNotFoundError:
            return None
        except OSError as error:
            return f"cannot inspect {parent}: {error}"
        if stat.S_ISLNK(mode):
            return f"{parent} is a symlink; this command never creates a file through one"
        if not stat.S_ISDIR(mode):
            return f"{parent} exists and is not a directory"
    try:
        (root / target).lstat()
    except FileNotFoundError:
        pass
    except OSError as error:
        return f"cannot inspect {target}: {error}"
    return None


def _record_created(
    snapshot: FileSnapshot, planned: ParsedManifest, created: tuple[RerenderEntry, ...]
) -> ManifestUpdate:
    """Plan the manifest with an ownership entry for each created doc and nothing else changed."""
    amended = copy.deepcopy(planned)
    cast(ParsedManifest, amended["ownership"]).update({entry.target: entry.artifact_id for entry in created})
    try:
        ScaffoldContract.from_manifest(amended)
    except ManifestShapeError as error:
        raise RegionRerenderError(f"cannot record the created docs in {MANIFEST_PATH}: {error}") from error
    return ManifestUpdate(snapshot, (json.dumps(amended, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def _check_creatable(root: Path, target: str) -> None:
    blocker = _blocker(root, target)
    if blocker is None and os.path.lexists(root / target):
        blocker = f"{target} appeared since planning; make a new plan"
    if blocker is not None:
        raise GuardedWriteError(blocker)


def _check_before_writes(report: RerenderReport, created: tuple[RerenderEntry, ...]) -> None:
    """Fail before the first write unless the manifest is unchanged and every doc to create is still absent."""
    try:
        for entry in created:
            _check_creatable(report.root, entry.target)
        report.check_manifest()
    except GuardedWriteError as error:
        action = f"create {', '.join(entry.target for entry in created)}" if created else "re-render managed regions"
        raise RegionRerenderError(f"cannot {action}: {error}; no file was changed") from error


def _create_and_record(report: RerenderReport, created: tuple[RerenderEntry, ...], rerendered: list[str]) -> None:
    """Create every planned doc, then write the manifest that records them, if any; on failure undo the creation."""
    root = report.root
    files: list[Path] = []
    directories: list[Path] = []
    try:
        for entry in created:
            assert entry.content is not None
            _check_creatable(root, entry.target)
            for parent in reversed(PurePosixPath(entry.target).parents[:-1]):
                if not os.path.lexists(root / parent):
                    report.check_manifest()
                    (root / parent).mkdir()
                    directories.append(root / parent)
            report.check_manifest()
            with (root / entry.target).open("xb") as handle:
                files.append(root / entry.target)
                handle.write(entry.content)
        update = report.manifest
        if update is not None:
            report.check_manifest()
            replace_snapshot(
                update.snapshot, update.content, temp_prefix=_TEMP_PREFIX, before_replace=report.check_manifest
            )
    except (GuardedWriteError, OSError) as error:
        left = _undo(root, files, directories)
        try:
            report.check_manifest()
        except (GuardedWriteError, OSError):
            manifest_state = f"this run did not write {MANIFEST_PATH}"
        else:
            manifest_state = f"{MANIFEST_PATH} is unchanged"
        targets = ", ".join(entry.target for entry in created)
        regions = f"already re-rendered {', '.join(rerendered)}" if rerendered else "no region was re-rendered"
        undone = (
            f"could not remove {', '.join(left)}, which this run created; remove it, then rerun the command"
            if left
            else "removed every doc and directory this run created, so rerun the command to finish"
        )
        raise RegionRerenderError(f"cannot create {targets}: {error}; {manifest_state}; {regions}; {undone}") from error


def _undo(root: Path, files: list[Path], directories: list[Path]) -> list[str]:
    """Remove the files, then the directories while empty, that this run created; return what is left."""
    left: list[str] = []
    for path in (*reversed(files), *reversed(directories)):
        try:
            if path in directories:
                path.rmdir()
            else:
                path.unlink()
        except OSError:
            left.append(path.relative_to(root).as_posix())
    return left


def _pending_write(entry: RerenderEntry) -> tuple[FileSnapshot, bytes]:
    if entry.snapshot is None or entry.content is None:
        raise RegionRerenderError(f"{entry.target} has no planned content to write")
    return entry.snapshot, entry.content


def _applied(entry: RerenderEntry, result: Literal["applied", "unchanged"] | None, recorded: bool) -> RerenderEntry:
    if entry.action == "create":
        detail = (
            f"recorded as {entry.artifact_id} in {MANIFEST_PATH}"
            if recorded
            else f"not recorded; {MANIFEST_PATH} has no ownership records"
        )
        return replace(entry, action="created", detail=detail)
    if result == "applied":
        return replace(entry, action="rerendered")
    if result == "unchanged":
        return replace(entry, action="current", detail="", diff="")
    return entry


def _diff(target: str, before: bytes, after: bytes) -> str:
    return "".join(
        difflib.unified_diff(
            before.decode("utf-8").splitlines(keepends=True),
            after.decode("utf-8").splitlines(keepends=True),
            fromfile=f"current/{target}",
            tofile=f"standard/{target}",
        )
    )
