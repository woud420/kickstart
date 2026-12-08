"""Read-only docs drift plan: re-render managed docs and compare.

Scope wall (documented in ``docs/contracts/plan-drift-scope.md``): this module
covers exactly the registry-rendered markdown projections inside their
ownership fences, the architecture README included. Broader envelope drift —
Makefile targets, CI workflows, artifact files — belongs to the schema-4.0
drift check; inserting fences into pre-fence repos belongs to the adopt write
path. Nothing here mutates the repository.

The comparison follows the manifest's ownership as ``kickstart adopt`` does
(``docs/contracts/managed-region-rerender.md``): the docs it would re-render
or create are compared, and every other managed doc is the project's own.

Statuses per managed artifact:

- ``in-sync``: the fenced region matches a candidate render byte-for-byte.
- ``not-managed``: ownership records the file as a seed, or does not record it
  and something other than kickstart's fenced doc is at its path; never
  compared and not a finding.
- ``would-create``: the managed file is missing.
- ``content-drift``: the fenced region differs (a unified diff against the
  closest candidate render is attached).
- ``unfenced``: the file exists with no fence — a pre-fence scaffold or
  hand-written file; reported as a structural fact, content never compared.
- ``malformed-markers``: fail-closed marker parsing rejected the file.
- ``unreadable``: the file could not be read as UTF-8 text.

Every render input comes from the manifest: the contract plus the recorded
project name. The architecture README's layout list sits outside its fence,
is project-owned and is never read.

A worker-kind manifest with recorded language selects exactly one docs profile.
Legacy manifests without language match either the TypeScript Worker profile or
the default Rust Worker profile.
"""

from __future__ import annotations

import difflib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from src.generator.artifact_checks import WORKING_TREE, ContentReader, owned_target
from src.generator.managed_artifacts import DOCS_ADDED_AFTER_OWNERSHIP, UNRECORDED_OWNERSHIP_SCOPE
from src.generator.markers import FencedRegion, find_fenced_region
from src.generator.projections import (
    PROFILE_DEFAULT,
    PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER,
    DocsProjection,
    ProjectionProfile,
    managed_docs_projections,
)
from src.generator.scaffold_contract import (
    MANIFEST_PATH,
    ScaffoldContract,
    load_parsed_manifest,
    manifest_project_name,
)
from src.utils.errors import KickstartError, ManifestShapeError, MarkerError

PlanStatus = Literal[
    "in-sync",
    "not-managed",
    "would-create",
    "content-drift",
    "unfenced",
    "malformed-markers",
    "unreadable",
]

_MISSING_DETAIL = "managed file missing"
_NOT_MANAGED_DETAIL = "ownership records this file as a seed or does not record it; not compared"


class DocsPlanTargetError(KickstartError):
    """Raised when the target repo or its manifest cannot be planned against."""


@dataclass(frozen=True)
class DocsPlanEntry:
    """Plan result for one managed docs artifact."""

    artifact_id: str
    target: str
    status: PlanStatus
    detail: str = ""
    diff: str = ""
    profile: str = ""

    @property
    def ok(self) -> bool:
        return self.status in ("in-sync", "not-managed")


@dataclass(frozen=True)
class DocsPlanReport:
    """Result of a read-only docs plan."""

    root: Path
    entries: tuple[DocsPlanEntry, ...]

    @property
    def in_sync(self) -> bool:
        return all(entry.ok for entry in self.entries)

    def to_json(self) -> str:
        """Machine-readable report for agents and CI."""
        payload = {
            "root": str(self.root),
            "in_sync": self.in_sync,
            "entries": [
                {
                    "artifact": entry.artifact_id,
                    "target": entry.target,
                    "status": entry.status,
                    "detail": entry.detail,
                    "diff": entry.diff,
                    "profile": entry.profile,
                }
                for entry in self.entries
            ],
        }
        return json.dumps(payload, indent=2) + "\n"


def inspect_docs(
    root: Path, *, artifact_ids: frozenset[str] | None = None, reader: ContentReader = WORKING_TREE
) -> DocsPlanReport:
    """Plan the managed docs of an existing repository, read-only.

    ``artifact_ids`` compares exactly those docs. Without it every managed doc
    gets an entry, compared when ``kickstart adopt`` would re-render or create
    it and ``not-managed`` otherwise.
    """
    if not root.is_dir():
        raise DocsPlanTargetError(f"plan target '{root}' is not an existing directory")
    resolved = root.resolve()

    contract, project_name = _contract_from_repo(resolved, reader)
    profiles = candidate_profiles(contract)
    renders = tuple(managed_docs_projections(contract, project_name, profile) for profile in profiles)

    if artifact_ids is not None:
        entries = tuple(
            _plan_entry(resolved, profiles, variants, reader)
            for variants in zip(*renders, strict=True)
            if variants[0].id in artifact_ids
        )
        return DocsPlanReport(root=resolved, entries=entries)

    scope = managed_scope(contract)
    recorded = None if contract.ownership is None else frozenset(record.path for record in contract.ownership)
    entries = tuple(
        _scoped_entry(resolved, _plan_entry(resolved, profiles, variants, reader), scope, recorded)
        for variants in zip(*renders, strict=True)
    )
    return DocsPlanReport(root=resolved, entries=entries)


def managed_scope(contract: ScaffoldContract) -> frozenset[str]:
    """Managed region ids the manifest records; without ownership records, the legacy fence scope.

    Shared by ``kickstart plan``, ``amend``, ``adopt`` and ``adopt --check``.
    """
    if contract.ownership is None:
        return UNRECORDED_OWNERSHIP_SCOPE
    return frozenset(
        record.artifact_id
        for record in contract.ownership
        if record.classification == "managed-region" and record.artifact_id is not None
    )


def _scoped_entry(
    resolved: Path, entry: DocsPlanEntry, scope: frozenset[str], recorded: frozenset[str] | None
) -> DocsPlanEntry:
    """Keep the entry for a doc ``kickstart adopt`` would re-render or create; any other doc is ``not-managed``.

    Mirrors ``region_rerender._plan_entry``. A doc added to the standard after
    ownership was recorded, which no record covers, is created while nothing
    (a file, a directory or a symlink) is at its path and, without ownership
    records, kept current while its file carries kickstart's fence.
    """
    if entry.artifact_id in scope:
        return entry
    unlisted = entry.artifact_id in DOCS_ADDED_AFTER_OWNERSHIP and (recorded is None or entry.target not in recorded)
    fenced = recorded is None and entry.status in ("in-sync", "content-drift")
    absent = entry.status == "would-create" and not os.path.lexists(resolved / entry.target)
    if unlisted and (fenced or absent):
        return entry
    return DocsPlanEntry(entry.artifact_id, entry.target, "not-managed", detail=_NOT_MANAGED_DETAIL)


def _contract_from_repo(resolved: Path, reader: ContentReader) -> tuple[ScaffoldContract, str]:
    try:
        parsed = load_parsed_manifest(resolved / MANIFEST_PATH, reader)
        return ScaffoldContract.from_manifest(parsed), manifest_project_name(parsed)
    except ManifestShapeError as error:
        raise DocsPlanTargetError(f"cannot plan against {MANIFEST_PATH}: {error}") from error


def candidate_profiles(contract: ScaffoldContract) -> tuple[ProjectionProfile, ...]:
    """Return the docs profiles a manifest can select; more than one means it cannot choose."""
    if contract.is_worker:
        if contract.language is None:
            return (PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER, PROFILE_DEFAULT)
        if contract.language == "typescript":
            return (PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER,)
        if contract.language == "rust":
            return (PROFILE_DEFAULT,)
        raise DocsPlanTargetError(f"unsupported Worker project.language: {contract.language!r}")
    return (PROFILE_DEFAULT,)


def _owned_region_or_entry(
    resolved: Path, artifact_id: str, target: str, reader: ContentReader
) -> FencedRegion | DocsPlanEntry:
    """Resolve a managed file to its owned region, or the entry explaining why not."""
    path = owned_target(resolved, target)
    if path is None:
        return DocsPlanEntry(
            artifact_id, target, "unreadable", detail="owned target resolves outside the project or cannot be resolved"
        )
    if not reader.is_file(path):
        return DocsPlanEntry(artifact_id, target, "would-create", detail=_MISSING_DETAIL)

    try:
        text = reader.read_text(path)
    except (OSError, UnicodeDecodeError) as error:
        return DocsPlanEntry(artifact_id, target, "unreadable", detail=str(error))

    try:
        region = find_fenced_region(text, artifact_id)
    except MarkerError as error:
        return DocsPlanEntry(artifact_id, target, "malformed-markers", detail=str(error))
    if region is None:
        return DocsPlanEntry(
            artifact_id,
            target,
            "unfenced",
            detail="no ownership fence (pre-fence scaffold or hand-written file); content not compared",
        )
    return region


def _plan_entry(
    resolved: Path,
    profiles: tuple[ProjectionProfile, ...],
    variants: tuple[DocsProjection, ...],
    reader: ContentReader,
) -> DocsPlanEntry:
    projection = variants[0]
    resolution = _owned_region_or_entry(resolved, projection.id, projection.target, reader)
    if isinstance(resolution, DocsPlanEntry):
        return resolution
    region = resolution

    for profile, variant in zip(profiles, variants, strict=True):
        if region.inner == variant.body:
            return DocsPlanEntry(projection.id, projection.target, "in-sync", profile=profile)

    candidate_diffs = [
        (_unified_diff(variant.body, region.inner, projection.target), profile)
        for profile, variant in zip(profiles, variants, strict=True)
    ]
    diff, profile = min(candidate_diffs, key=lambda pair: len(pair[0]))
    detail = "owned region differs from the current standard's render"
    if len(profiles) > 1:
        detail += f" (closest candidate profile: {profile})"
    return DocsPlanEntry(projection.id, projection.target, "content-drift", detail=detail, diff=diff)


def _unified_diff(expected: str, actual: str, target: str) -> str:
    return "".join(
        difflib.unified_diff(
            expected.splitlines(keepends=True),
            actual.splitlines(keepends=True),
            fromfile=f"expected/{target}",
            tofile=f"actual/{target}",
        )
    )
