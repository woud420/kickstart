"""Re-render kickstart-managed fenced regions to the current standard (`kickstart adopt [--apply]`).

When the standard render of a managed doc changes, every existing repository
reports `content-drift` for it. This module is the remedy
(``docs/decisions/managed-region-rerender.md``): every managed region in scope
whose fenced content differs from ``managed_docs_projections`` is replaced
whole inside the fence it already has. Without ``--apply`` it only plans.

- Scope is the one ``kickstart amend`` and ``adopt --check`` use: with recorded
  ownership, only docs recorded as managed regions; with unrecorded ownership
  (a migrated manifest), every managed doc.
- A managed doc that is missing, unfenced, malformed or unreadable is left
  alone and reported. Every other region is still re-rendered.
- Nothing outside a fence is written, with one named exception,
  ``carry_layout_over``: an architecture README whose fence still holds the
  `## Layout` list kickstart wrote there before the list moved out of the fence.
- Writes use the snapshot-guarded replacement ``migrate`` and ``amend`` use.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import difflib
import json
from pathlib import Path
import re
from typing import Literal

from src.generator.docs_plan import DocsPlanTargetError, candidate_profiles
from src.generator.guarded_write import FileSnapshot, check_snapshot, replace_snapshot
from src.generator.layouts import ARCHITECTURE_LAYOUT_OWNERSHIP
from src.generator.managed_artifacts import ARCHITECTURE_ARTIFACT
from src.generator.manifest_amend import managed_scope, plan_region
from src.generator.manifest_types import JsonValue
from src.generator.markers import find_fenced_region, replace_fenced_region
from src.generator.projections import DocsProjection, ProjectionProfile, managed_docs_projections
from src.generator.scaffold_contract import (
    MANIFEST_PATH,
    ScaffoldContract,
    load_parsed_manifest,
    manifest_project_name,
)
from src.utils.errors import GuardedWriteError, ManifestShapeError, MarkerError, RegionRerenderError

RerenderAction = Literal[
    "rerender", "rerendered", "current", "not-managed", "missing", "unfenced", "malformed-markers", "unreadable"
]
FINDING_ACTIONS: frozenset[RerenderAction] = frozenset({"missing", "unfenced", "malformed-markers", "unreadable"})

LAYOUT_HEADING = "## Layout"
# A level-1 or level-2 heading ends the fenced Layout section; deeper headings belong to it.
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
        """A managed doc this command leaves for the project: missing, unfenced, malformed or unreadable."""
        return self.action in FINDING_ACTIONS


@dataclass(frozen=True)
class RerenderReport:
    """One entry per managed doc, planned (dry run) or after ``apply_rerender``."""

    root: Path
    entries: tuple[RerenderEntry, ...]
    applied: bool = False

    @property
    def writes(self) -> tuple[str, ...]:
        """Files the dry run would write, or the apply wrote."""
        return tuple(entry.target for entry in self.entries if entry.action in ("rerender", "rerendered"))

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
    contract, project_name = _manifest_inputs(resolved)
    scope = managed_scope(contract)
    projections = managed_docs_projections(contract, project_name, _docs_profile(contract))
    return RerenderReport(resolved, tuple(_plan_entry(resolved, projection, scope) for projection in projections))


def apply_rerender(report: RerenderReport) -> RerenderReport:
    """Write every planned region and return the report with what was written.

    Every snapshot is checked before the first write, so a file changed since
    planning writes nothing. If a replacement still fails partway, the regions
    already written hold the standard render and rerunning finishes the rest.
    """
    pending = tuple(_pending_write(entry) for entry in report.entries if entry.action == "rerender")
    results: dict[str, Literal["applied", "unchanged"]] = {}
    try:
        for snapshot, content in pending:
            if snapshot.path.read_bytes() != content:
                check_snapshot(snapshot)
        for snapshot, content in pending:
            results[snapshot.target] = replace_snapshot(snapshot, content, temp_prefix=_TEMP_PREFIX)
    except (GuardedWriteError, OSError) as error:
        written = [target for target, result in results.items() if result == "applied"]
        state = (
            f"; already re-rendered {', '.join(written)}, so rerun the command to finish"
            if written
            else "; no file was changed"
        )
        raise RegionRerenderError(f"cannot re-render managed regions: {error}{state}") from error
    entries = tuple(_applied(entry, results.get(entry.target)) for entry in report.entries)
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
    tail = text[region.inner_end :]  # the end marker line and everything below it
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


def _manifest_inputs(root: Path) -> tuple[ScaffoldContract, str]:
    path = root / MANIFEST_PATH
    if not path.is_file():
        raise RegionRerenderError(
            f"{MANIFEST_PATH} is missing or not a file; re-rendering managed regions needs a valid manifest "
            "(`kickstart adopt --check` reports on a repository without one)"
        )
    try:
        parsed = load_parsed_manifest(path)
        return ScaffoldContract.from_manifest(parsed), manifest_project_name(parsed)
    except ManifestShapeError as error:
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


def _plan_entry(root: Path, projection: DocsProjection, scope: frozenset[str] | None) -> RerenderEntry:
    region = plan_region(root, projection, scope)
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


def _pending_write(entry: RerenderEntry) -> tuple[FileSnapshot, bytes]:
    if entry.snapshot is None or entry.content is None:
        raise RegionRerenderError(f"{entry.target} has no planned content to write")
    return entry.snapshot, entry.content


def _applied(entry: RerenderEntry, result: Literal["applied", "unchanged"] | None) -> RerenderEntry:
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
