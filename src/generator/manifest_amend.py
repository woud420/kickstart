"""Plan and apply a change to one recorded scaffold fact and the managed regions rendered from it.

`kickstart amend` is the narrowest manifest write outside migration
(``docs/decisions/manifest-amendment.md``). One invocation changes one fact
from the closed ``AMENDABLE_FACTS`` registry in a valid schema-4.0 manifest.
A managed region depends on the fact exactly when its render from the amended
manifest differs from its render from the current one. Only those regions are
re-rendered, each replaced whole inside the fence it already has; regions that
do not depend on the fact are never touched, even when they drifted. Seeds,
content outside fences, missing files and missing fences are never written. Apply replaces the regions first and the manifest last through the
snapshot-guarded replacement ``kickstart migrate`` uses, so an interrupted
apply leaves the old fact recorded and the same command converges.
"""

from __future__ import annotations

from collections.abc import Callable
import copy
from dataclasses import dataclass, field
import difflib
import hashlib
import json
from pathlib import Path
from typing import Literal

from src.generator.docs_plan import DocsPlanTargetError, candidate_profiles
from src.generator.guarded_write import (
    FileSnapshot,
    check_snapshot,
    manifest_path,
    replace_snapshot,
    snapshot_file,
)
from src.generator.manifest_types import JsonValue, ParsedManifest
from src.generator.markers import find_fenced_region, replace_fenced_region
from src.generator.projections import DocsProjection, ProjectionProfile, managed_docs_projections
from src.generator.scaffold_contract import MANIFEST_PATH, ScaffoldContract, manifest_project_name
from src.generator.service_capabilities import ServiceExtensionSupport, normalize_framework, service_extension_support
from src.utils.errors import GuardedWriteError, ManifestAmendError, ManifestShapeError, MarkerError

FactValue = str | tuple[str, ...] | None
RegionStatus = Literal["rerender", "current", "not-managed", "missing", "unfenced", "malformed-markers", "unreadable"]
AmendAction = Literal["planned", "already-current", "applied", "unchanged", "blocked"]

BLOCKING_STATUSES: frozenset[RegionStatus] = frozenset({"missing", "unfenced", "malformed-markers", "unreadable"})
_LEGACY_VERSIONS = frozenset({"3.0", "3.1", "3.2"})
_TEMP_PREFIX = ".kickstart-amend-"


@dataclass(frozen=True)
class FactRule:
    """What one project may record for a fact.

    ``allowed`` lists the values ``--set`` accepts in canonical order (list
    facts are recorded in this order); ``max_items`` bounds how many a list
    fact records together; ``unset`` says whether ``--unset`` applies.
    """

    allowed: tuple[str, ...]
    max_items: int = 1
    unset: bool = True


@dataclass(frozen=True)
class AmendableFact:
    """One recorded fact ``kickstart amend`` may change, with its per-project rule."""

    section: str
    key: str
    is_list: bool
    rule: Callable[[ScaffoldContract], FactRule]

    @property
    def name(self) -> str:
        return f"{self.section}.{self.key}"


def _is_container_service(contract: ScaffoldContract) -> bool:
    return contract.project_kind == "service" and not contract.is_worker


def _extension_rule(
    values: Callable[[ServiceExtensionSupport], tuple[str, ...]],
) -> Callable[[ScaffoldContract], FactRule]:
    """Allow the extension values the generator supports for this service; unset applies everywhere."""

    def rule(contract: ScaffoldContract) -> FactRule:
        if not _is_container_service(contract) or contract.language is None:
            return FactRule(())
        support = service_extension_support(
            language=contract.language, runtime="container", framework=contract.framework
        )
        return FactRule(values(support))

    return rule


# A container service records `local`, or `kubernetes` with --helm (src/generator/service.py).
# A system records its runtime profile's platforms (src/generator/monorepo.py) and always
# generates Compose, so `local` lets a system that dropped its Kubernetes or Worker
# scaffolding record that it runs through Compose only.
_SERVICE_PLATFORMS = ("local", "kubernetes")
_SYSTEM_PLATFORMS = ("kubernetes", "cloudflare-workers", "local")


def _platform_rule(contract: ScaffoldContract) -> FactRule:
    if _is_container_service(contract):
        return FactRule(_SERVICE_PLATFORMS, unset=False)
    if contract.project_kind == "system":
        return FactRule(_SYSTEM_PLATFORMS, max_items=len(_SYSTEM_PLATFORMS), unset=False)
    return FactRule((), unset=False)


def _kubernetes_artifact_rule(contract: ScaffoldContract) -> FactRule:
    # Services record `helm` with --helm; systems record their Kubernetes artifact tool
    # (the kubernetes runtime profile's artifact tools in src/stack/defaults.py).
    if _is_container_service(contract):
        return FactRule(("helm",))
    if contract.project_kind == "system":
        return FactRule(("kustomize", "helm"))
    return FactRule(())


# Systems record the providers of their --cloud profile (src/stack/defaults.py), in this order.
_SYSTEM_PROVIDERS = ("aws", "gcp", "cloudflare")


def _provider_rule(contract: ScaffoldContract) -> FactRule:
    if contract.project_kind == "system":
        return FactRule(_SYSTEM_PROVIDERS, max_items=len(_SYSTEM_PROVIDERS))
    return FactRule((), unset=False)


AMENDABLE_FACTS: tuple[AmendableFact, ...] = (
    AmendableFact("extensions", "database", is_list=False, rule=_extension_rule(lambda support: support.databases)),
    AmendableFact("extensions", "cache", is_list=False, rule=_extension_rule(lambda support: support.caches)),
    AmendableFact("extensions", "auth", is_list=False, rule=_extension_rule(lambda support: support.auth)),
    AmendableFact("execution", "platforms", is_list=True, rule=_platform_rule),
    AmendableFact("artifacts", "kubernetes", is_list=False, rule=_kubernetes_artifact_rule),
    AmendableFact("provider", "targets", is_list=True, rule=_provider_rule),
)


def amendable_fact(name: str) -> AmendableFact:
    """Return the registry entry for a fact name, rejecting every fact outside the closed list."""
    for fact in AMENDABLE_FACTS:
        if fact.name == name:
            return fact
    names = ", ".join(fact.name for fact in AMENDABLE_FACTS)
    raise ManifestAmendError(f"'{name}' is not an amendable fact; amendable facts: {names}")


@dataclass(frozen=True)
class RegionPlan:
    """One managed region whose render depends on the amended fact."""

    artifact_id: str
    target: str
    status: RegionStatus
    detail: str = ""
    snapshot: FileSnapshot | None = field(default=None, repr=False)
    content: bytes | None = field(default=None, repr=False)

    @property
    def diff(self) -> str:
        if self.snapshot is None or self.content is None:
            return ""
        return _diff(self.target, self.snapshot.content, self.content)


@dataclass(frozen=True)
class AmendPlan:
    """A reviewed change to one fact: the manifest snapshot, its target and the dependent regions."""

    root: Path
    fact: str
    current: FactValue
    requested: FactValue
    manifest: FileSnapshot = field(repr=False)
    target_json: str = field(repr=False)
    regions: tuple[RegionPlan, ...] = ()

    @property
    def already_current(self) -> bool:
        return self.current == self.requested

    @property
    def blocked(self) -> bool:
        return any(region.status in BLOCKING_STATUSES for region in self.regions)

    @property
    def writes(self) -> tuple[tuple[FileSnapshot, bytes], ...]:
        """Files apply replaces, in order: re-rendered regions first, the manifest last."""
        regions = tuple(
            (region.snapshot, region.content)
            for region in self.regions
            if region.status == "rerender" and region.snapshot is not None and region.content is not None
        )
        if self.already_current:
            return regions
        return (*regions, (self.manifest, self.target_json.encode("utf-8")))

    @property
    def source_sha256(self) -> str:
        """Digest of the manifest and every dependent managed doc as this plan read them."""
        snapshots = (self.manifest, *(region.snapshot for region in self.regions if region.snapshot is not None))
        digest = hashlib.sha256()
        for snapshot in snapshots:
            digest.update(f"{snapshot.target}\0{hashlib.sha256(snapshot.content).hexdigest()}\n".encode("utf-8"))
        return digest.hexdigest()

    @property
    def diff(self) -> str:
        manifest = _diff(MANIFEST_PATH, self.manifest.content, self.target_json.encode("utf-8"))
        return manifest + "".join(region.diff for region in self.regions)

    def to_json(self, action: AmendAction) -> str:
        payload: dict[str, JsonValue] = {
            "root": str(self.root),
            "fact": self.fact,
            "current": _json_value(self.current),
            "requested": _json_value(self.requested),
            "ready": not self.blocked,
            "action": action,
            "source_sha256": self.source_sha256,
            "writes": [snapshot.target for snapshot, _ in self.writes],
            "regions": [
                {
                    "artifact": region.artifact_id,
                    "target": region.target,
                    "status": region.status,
                    "detail": region.detail,
                }
                for region in self.regions
            ],
            "diff": self.diff,
        }
        return json.dumps(payload, indent=2) + "\n"


def describe_value(value: FactValue) -> str:
    """Render a fact value for the human report."""
    if value is None:
        return "(unset)"
    if isinstance(value, tuple):
        return ",".join(value) if value else "(none)"
    return value


def plan_amendment(root: Path, fact_name: str, value: str | None) -> AmendPlan:
    """Plan setting (``value``) or unsetting (``None``) one fact, read-only."""
    fact = amendable_fact(fact_name)
    if not root.is_dir():
        raise ManifestAmendError(f"amend target '{root}' is not an existing directory")
    resolved = root.resolve()
    try:
        manifest = snapshot_file(manifest_path(resolved), MANIFEST_PATH)
    except GuardedWriteError as error:
        raise ManifestAmendError(str(error)) from error
    source, contract, project_name = _schema4_source(manifest.content)
    requested = _requested_value(fact, contract, value)
    current = _recorded_value(fact, source)
    if current == requested:
        return AmendPlan(resolved, fact.name, current, requested, manifest, manifest.content.decode("utf-8"))

    amended = _amended_manifest(fact, source, requested)
    try:
        amended_contract = ScaffoldContract.from_manifest(amended)
    except ManifestShapeError as error:
        raise ManifestAmendError(f"the amended manifest would fail schema 4.0 validation: {error}") from error
    target_json = json.dumps(amended, indent=2, sort_keys=True) + "\n"
    regions = _dependent_regions(resolved, contract, amended_contract, project_name)
    return AmendPlan(resolved, fact.name, current, requested, manifest, target_json, regions)


def apply_amendment(plan: AmendPlan, *, expected_sha256: str | None = None) -> Literal["applied", "unchanged"]:
    """Write the reviewed plan: dependent regions first, the manifest last.

    Every snapshot is checked before the first write, so a detected change
    writes nothing. If a replacement still fails partway, the files already
    replaced are re-rendered regions, the manifest keeps its old value, and
    rerunning the same command finishes the change.
    """
    if plan.blocked:
        raise ManifestAmendError("the amendment plan is blocked; no file was changed")
    if expected_sha256 is not None and expected_sha256 != plan.source_sha256:
        raise ManifestAmendError(
            "the manifest or a dependent managed doc differs from the reviewed SHA-256; make a new plan"
        )
    writes = plan.writes
    if not writes:
        return "unchanged"
    written: list[str] = []
    results: list[Literal["applied", "unchanged"]] = []
    try:
        manifest_path(plan.root)
        for snapshot, content in writes:
            if snapshot.path.read_bytes() != content:
                check_snapshot(snapshot)
        for snapshot, content in writes:
            results.append(replace_snapshot(snapshot, content, temp_prefix=_TEMP_PREFIX))
            if results[-1] == "applied":
                written.append(snapshot.target)
    except (GuardedWriteError, OSError) as error:
        state = (
            f"; already re-rendered {', '.join(written)} but the manifest is unchanged, so rerun the same command"
            if written
            else "; no file was changed"
        )
        raise ManifestAmendError(f"cannot apply the amendment: {error}{state}") from error
    return "applied" if "applied" in results else "unchanged"


def _schema4_source(content: bytes) -> tuple[ParsedManifest, ScaffoldContract, str]:
    try:
        source = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ManifestAmendError(f"{MANIFEST_PATH} is not valid UTF-8 JSON: {error}") from error
    if not isinstance(source, dict):
        raise ManifestAmendError(f"{MANIFEST_PATH} is not a JSON object")
    version = source.get("schema_version")
    if isinstance(version, str) and version in _LEGACY_VERSIONS:
        raise ManifestAmendError(
            f"{MANIFEST_PATH} is schema {version}; run `kickstart migrate` to reach 4.0 before amending it"
        )
    if version != "4.0":
        raise ManifestAmendError(f"amend supports only schema 4.0 manifests, not schema_version {version!r}")
    try:
        return source, ScaffoldContract.from_manifest(source), manifest_project_name(source)
    except ManifestShapeError as error:
        raise ManifestAmendError(f"cannot amend an invalid manifest: {error}") from error


def _project_label(contract: ScaffoldContract) -> str:
    if contract.is_worker:
        return f"{contract.language} Cloudflare Worker service"
    if contract.project_kind == "service" and contract.language is not None:
        framework = normalize_framework(language=contract.language, framework=contract.framework)
        return f"{contract.language}/{framework} container service"
    return contract.project_kind


def _requested_value(fact: AmendableFact, contract: ScaffoldContract, value: str | None) -> FactValue:
    rule = fact.rule(contract)
    label = _project_label(contract)
    if value is None:
        if not rule.unset:
            raise ManifestAmendError(f"{fact.name} cannot be unset for a {label}")
        return () if fact.is_list else None
    if not rule.allowed:
        raise ManifestAmendError(f"{fact.name} cannot be set for a {label}")
    supported = ", ".join(rule.allowed)
    items = value.split(",") if fact.is_list else [value]
    if any(item not in rule.allowed for item in items):
        raise ManifestAmendError(f"unsupported {fact.name} value '{value}' for a {label}; supported: {supported}")
    if len(set(items)) != len(items):
        raise ManifestAmendError(f"{fact.name} value '{value}' repeats an item")
    if len(items) > rule.max_items:
        raise ManifestAmendError(f"a {label} records exactly one {fact.name} value; supported: {supported}")
    if fact.is_list:
        return tuple(item for item in rule.allowed if item in items)
    return value


def _section(manifest: ParsedManifest, fact: AmendableFact) -> ParsedManifest:
    section = manifest.get(fact.section)
    if not isinstance(section, dict):
        raise ManifestAmendError(f"manifest {fact.section} is not an object")
    return section


def _recorded_value(fact: AmendableFact, manifest: ParsedManifest) -> FactValue:
    raw = _section(manifest, fact).get(fact.key)
    if fact.is_list:
        if raw is None:
            return ()
        if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
            raise ManifestAmendError(f"manifest {fact.name} is not a list of strings")
        return tuple(str(item) for item in raw)
    if raw is not None and not isinstance(raw, str):
        raise ManifestAmendError(f"manifest {fact.name} is not a string")
    return raw


def _amended_manifest(fact: AmendableFact, source: ParsedManifest, requested: FactValue) -> ParsedManifest:
    amended = copy.deepcopy(source)
    section = _section(amended, fact)
    if requested is None:
        section.pop(fact.key, None)
    elif isinstance(requested, tuple):
        section[fact.key] = list(requested)
    else:
        section[fact.key] = requested
    return amended


def _single_profile(contract: ScaffoldContract) -> ProjectionProfile:
    try:
        profiles = candidate_profiles(contract)
    except DocsPlanTargetError as error:
        raise ManifestAmendError(str(error)) from error
    if len(profiles) != 1:
        raise ManifestAmendError("the manifest does not select one docs profile; refusing to guess which to render")
    return profiles[0]


def _dependent_regions(
    root: Path, contract: ScaffoldContract, amended: ScaffoldContract, project_name: str
) -> tuple[RegionPlan, ...]:
    profile = _single_profile(contract)
    if _single_profile(amended) != profile:
        raise ManifestAmendError("the amendment would change the docs profile; refusing to re-render")
    before = managed_docs_projections(contract, project_name, profile)
    after = managed_docs_projections(amended, project_name, profile)
    scope = managed_scope(contract)
    return tuple(
        plan_region(root, projection, scope)
        for previous, projection in zip(before, after, strict=True)
        if previous.body != projection.body
    )


def managed_scope(contract: ScaffoldContract) -> frozenset[str] | None:
    """Managed region ids the manifest records; ``None`` keeps the legacy full fence scope.

    Shared with ``kickstart adopt --apply`` (``src/generator/region_rerender.py``).
    """
    if contract.ownership is None:
        return None
    return frozenset(
        record.artifact_id
        for record in contract.ownership
        if record.classification == "managed-region" and record.artifact_id is not None
    )


def plan_region(root: Path, projection: DocsProjection, scope: frozenset[str] | None) -> RegionPlan:
    """Plan replacing one managed region with ``projection.body`` inside the fence it already has.

    Shared with ``kickstart adopt --apply``, which adds the architecture README's
    Layout carry-over (``src/generator/region_rerender.py``).
    """
    def entry(status: RegionStatus, detail: str) -> RegionPlan:
        return RegionPlan(projection.id, projection.target, status, detail)

    if scope is not None and projection.id not in scope:
        return entry("not-managed", "ownership records this file as a seed or does not record it; not re-rendered")
    path = root / projection.target
    try:
        if not path.exists() and not path.is_symlink():
            return entry("missing", "the managed file is missing; this command never creates it")
        if path.resolve() != path:
            return entry(
                "unreadable", "the managed file is reached through a symlink; this command never writes through one"
            )
        snapshot = snapshot_file(path, projection.target)
        text = snapshot.content.decode("utf-8")
    except (GuardedWriteError, OSError, RuntimeError, UnicodeDecodeError) as error:
        return entry("unreadable", str(error))
    try:
        region = find_fenced_region(text, projection.id)
    except MarkerError as error:
        return entry("malformed-markers", str(error))
    if region is None:
        return entry("unfenced", "no ownership fence; this command never inserts one")
    updated = replace_fenced_region(text, projection.id, projection.body)
    if updated == text:
        return RegionPlan(projection.id, projection.target, "current", "already holds the amended render", snapshot)
    return RegionPlan(projection.id, projection.target, "rerender", "", snapshot, updated.encode("utf-8"))


def _diff(target: str, before: bytes, after: bytes) -> str:
    return "".join(
        difflib.unified_diff(
            before.decode("utf-8", errors="replace").splitlines(keepends=True),
            after.decode("utf-8", errors="replace").splitlines(keepends=True),
            fromfile=f"current/{target}",
            tofile=f"amended/{target}",
        )
    )


def _json_value(value: FactValue) -> JsonValue:
    return list(value) if isinstance(value, tuple) else value
