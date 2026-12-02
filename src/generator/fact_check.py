"""Read-only, existence-only evidence check for recorded scaffold facts."""

from collections.abc import Iterator
from dataclasses import dataclass, fields
from functools import cached_property
import json
from pathlib import Path
import re
import tomllib
from typing import Literal, TypedDict

from src.generator.artifact_checks import owned_target
from src.generator.fact_rules import FACT_RULES, Evidence, EvidenceKind
from src.generator.scaffold_contract import ScaffoldArtifacts, ScaffoldContract, ScaffoldServiceExtensions


FactStatus = Literal["supported", "unsupported", "unchecked"]

_RULES = {(rule.fact, rule.value): rule for rule in FACT_RULES}
_CARGO_TABLES = ("dependencies", "dev-dependencies", "build-dependencies")
_NPM_TABLES = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
_PYTHON_NAME = re.compile(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


class EvidencePayload(TypedDict):
    kind: EvidenceKind
    target: str


class FactPayload(TypedDict):
    fact: str
    value: str
    expected: list[EvidencePayload]
    status: FactStatus
    detail: str


@dataclass(frozen=True)
class FactFinding:
    """Whether the repository still shows evidence for one recorded fact."""

    fact: str
    value: str
    status: FactStatus
    expected: tuple[Evidence, ...] = ()
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.status != "unsupported"

    def payload(self) -> FactPayload:
        return {
            "fact": self.fact,
            "value": self.value,
            "expected": [{"kind": item.kind, "target": item.target} for item in self.expected],
            "status": self.status,
            "detail": self.detail,
        }


def recorded_facts(contract: ScaffoldContract) -> tuple[tuple[str, str], ...]:
    """Return checkable (fact, value) pairs in deterministic manifest order."""
    facts: list[tuple[str, str]] = []
    records: tuple[tuple[str, ScaffoldServiceExtensions | ScaffoldArtifacts], ...] = (
        ("extensions", contract.service_extensions),
        ("artifacts", contract.artifacts),
    )
    for prefix, record in records:
        for field in fields(record):
            value = getattr(record, field.name)
            if isinstance(value, str):
                facts.append((f"{prefix}.{field.name}", value))
    facts.extend(("execution.platforms", platform) for platform in contract.runtime_platforms)
    return tuple(facts)


def inspect_facts(root: Path, contract: ScaffoldContract) -> tuple[FactFinding, ...]:
    """Check each recorded fact against its rule without writing or running anything."""
    repository = _Repository(root)
    return tuple(_finding(fact, value, repository) for fact, value in recorded_facts(contract))


def _finding(fact: str, value: str, repository: "_Repository") -> FactFinding:
    rule = _RULES.get((fact, value))
    if rule is None:
        return FactFinding(fact, value, "unchecked", detail="no evidence rule covers this recorded value")
    found = [item.describe() for item in rule.evidence if repository.present(item)]
    if found:
        return FactFinding(fact, value, "supported", rule.evidence, f"found {', '.join(found)}")
    unreadable = sorted({source for item in rule.evidence for source in repository.unreadable(item)})
    if unreadable:
        detail = f"absence not established; unreadable: {', '.join(unreadable)}"
        return FactFinding(fact, value, "unchecked", rule.evidence, detail)
    return FactFinding(fact, value, "unsupported", rule.evidence, "none of the expected evidence is present")


@dataclass(frozen=True)
class _DeclaredDependencies:
    names: frozenset[str]
    unreadable: tuple[str, ...]


class _Repository:
    """Existence lookups confined to the repository root."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def present(self, evidence: Evidence) -> bool:
        if evidence.kind == "dependency":
            return evidence.target in self.dependencies.names
        path = owned_target(self.root, evidence.target.rstrip("/"))
        if path is None:
            return False
        return path.is_dir() if evidence.target.endswith("/") else path.is_file()

    def unreadable(self, evidence: Evidence) -> tuple[str, ...]:
        if evidence.kind == "dependency":
            return self.dependencies.unreadable
        return (evidence.target,) if owned_target(self.root, evidence.target.rstrip("/")) is None else ()

    @cached_property
    def dependencies(self) -> _DeclaredDependencies:
        names: set[str] = set()
        unreadable: list[str] = []
        manifests = sorted(path.name for path in self.root.glob("requirements*.txt"))
        for name in ("pyproject.toml", *manifests, "Cargo.toml", "package.json", "go.mod"):
            path = owned_target(self.root, name)
            if path is None:
                unreadable.append(name)
                continue
            if not path.is_file():
                continue
            try:
                names.update(_declared_names(name, path.read_text(encoding="utf-8")))
            except (OSError, UnicodeDecodeError, ValueError):
                unreadable.append(name)
        return _DeclaredDependencies(frozenset(names), tuple(unreadable))


def _declared_names(manifest: str, text: str) -> Iterator[str]:
    """Yield normalized dependency names; malformed TOML or JSON raises ValueError."""
    if manifest == "pyproject.toml":
        yield from _pyproject_names(tomllib.loads(text))
    elif manifest == "Cargo.toml":
        yield from _cargo_names(tomllib.loads(text))
    elif manifest == "package.json":
        data = json.loads(text)
        yield from (name.lower() for table in _NPM_TABLES for name in _keys(_get(data, table)))
    elif manifest == "go.mod":
        yield from _go_names(text)
    else:
        yield from _requirement_names(text)


def _pyproject_names(data: object) -> Iterator[str]:
    specs = [*_strings(_get(data, "project", "dependencies"))]
    for group in (*_values(_get(data, "project", "optional-dependencies")), *_values(_get(data, "dependency-groups"))):
        specs.extend(_strings(group))
    poetry = _get(data, "tool", "poetry")
    keys = [*_keys(_get(poetry, "dependencies")), *_keys(_get(poetry, "dev-dependencies"))]
    for group in _values(_get(poetry, "group")):
        keys.extend(_keys(_get(group, "dependencies")))
    for spec in (*specs, *keys):
        name = _python_name(spec)
        if name is not None:
            yield name


def _requirement_names(text: str) -> Iterator[str]:
    # Only the leading name is read, so trailing markers, URLs and comments never matter.
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith(("#", "-")):
            name = _python_name(line)
            if name is not None:
                yield name


def _cargo_names(data: object) -> Iterator[str]:
    tables = [_get(data, table) for table in _CARGO_TABLES]
    tables.append(_get(data, "workspace", "dependencies"))
    for target in _values(_get(data, "target")):
        tables.extend(_get(target, table) for table in _CARGO_TABLES)
    for table in tables:
        for name in _keys(table):
            yield name.lower().replace("_", "-")
            package = _get(table, name, "package")
            if isinstance(package, str):
                yield package.lower().replace("_", "-")


def _go_names(text: str) -> Iterator[str]:
    in_block = False
    for raw in text.splitlines():
        words = raw.split("//", 1)[0].replace("(", " ( ").replace(")", " ) ").split()
        if in_block:
            if words[:1] == [")"]:
                in_block = False
            elif words:
                yield _go_module(words[0])
        elif words[:2] == ["require", "("]:
            in_block = True
        elif words[:1] == ["require"] and len(words) > 1:
            yield _go_module(words[1])


def _go_module(path: str) -> str:
    return re.sub(r"/v\d+$", "", path.lower())


def _python_name(spec: str) -> str | None:
    match = _PYTHON_NAME.match(spec)
    return re.sub(r"[-_.]+", "-", match.group(1)).lower() if match else None


def _get(value: object, *keys: str) -> object:
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def _keys(value: object) -> tuple[str, ...]:
    return tuple(key for key in value if isinstance(key, str)) if isinstance(value, dict) else ()


def _values(value: object) -> tuple[object, ...]:
    return tuple(value.values()) if isinstance(value, dict) else ()


def _strings(value: object) -> tuple[str, ...]:
    return tuple(item for item in value if isinstance(item, str)) if isinstance(value, list) else ()
