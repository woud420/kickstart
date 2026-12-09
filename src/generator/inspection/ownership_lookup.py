"""Read-only per-path ownership lookup across nested manifests, for commit hooks.

Each path resolves to its nearest enclosing `.kickstart/scaffold.json`. Paths are
grouped by manifest and each manifest is inspected once through
`inspect_ownership`, so a path's answer is the comparison `plan --ownership`
makes. Directory arguments are not expanded: ownership records files, so a
directory reports `unmanaged`.
"""

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
from typing import Literal

from src.generator.artifact_checks import WORKING_TREE, ContentReader
from src.generator.manifest.manifest_types import MANIFEST_PATH
from src.generator.inspection.ownership_check import OwnershipEntry, OwnershipReport, inspect_ownership
from src.utils.errors import OwnershipLookupError, OwnershipPlanTargetError

PathClassification = Literal["managed-region", "structural", "seed", "unmanaged"]
PathStatus = Literal["in-sync", "drifted", "not-checked", "unmanaged"]

_STAGED_FILE_MODES = frozenset({"100644", "100755"})
_STAGED_SYMLINK_MODE = "120000"


@dataclass(frozen=True)
class PathOwnership:
    """Answer for one path argument; `ownership_status` is the underlying `plan --ownership` status."""

    path: str
    manifest: Path | None
    target: str | None
    classification: PathClassification
    status: PathStatus
    check: str = ""
    ownership_status: str = ""
    detail: str = ""
    diff: str = ""


@dataclass(frozen=True)
class OwnershipLookup:
    staged: bool
    paths: tuple[PathOwnership, ...]

    @property
    def in_sync(self) -> bool:
        return all(answer.status != "drifted" for answer in self.paths)

    def to_json(self) -> str:
        return (
            json.dumps(
                {
                    "staged": self.staged,
                    "in_sync": self.in_sync,
                    "paths": [
                        {
                            "path": a.path,
                            "manifest": None if a.manifest is None else str(a.manifest),
                            "target": a.target,
                            "classification": a.classification,
                            "status": a.status,
                            "check": a.check,
                            "ownership_status": a.ownership_status,
                            "detail": a.detail,
                            "diff": a.diff,
                        }
                        for a in self.paths
                    ],
                },
                indent=2,
            )
            + "\n"
        )


@dataclass(frozen=True)
class _IndexEntry:
    mode: str
    blob: str


class GitIndexReader:
    """Reads the git index, the snapshot the next commit records, instead of the working tree.

    One `git cat-file --batch` process serves every blob read of a lookup.
    """

    def __init__(self, toplevel: Path, entries: Mapping[str, _IndexEntry], blobs: subprocess.Popen[bytes]) -> None:
        self._toplevel = toplevel
        self._entries = entries
        self._blobs = blobs

    @classmethod
    @contextmanager
    def open(cls, cwd: Path) -> Iterator["GitIndexReader"]:
        try:
            toplevel = Path(os.fsdecode(_git(cwd, "rev-parse", "--show-toplevel")).rstrip("\n")).resolve()
            # From the top level: ls-files lists only the current directory's subtree, relative to it.
            listing = _git(toplevel, "ls-files", "--stage", "-z")
        except OSError as error:
            raise OwnershipLookupError(f"--staged needs a git work tree: {error}") from error
        entries: dict[str, _IndexEntry] = {}
        for record in listing.split(b"\0"):
            meta, _, path = record.partition(b"\t")
            if not path:
                continue
            mode, blob, stage = meta.decode("ascii").split()
            # Unmerged paths have no stage-0 entry; git refuses to commit them anyway.
            if stage == "0":
                entries[os.fsdecode(path)] = _IndexEntry(mode, blob)
        command = ["git", "cat-file", "--batch"]
        with subprocess.Popen(command, cwd=toplevel, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as blobs:
            yield cls(toplevel, entries, blobs)

    def is_file(self, path: Path) -> bool:
        entry = self._entry(path)
        return entry is not None and (entry.mode in _STAGED_FILE_MODES or entry.mode == _STAGED_SYMLINK_MODE)

    def read_text(self, path: Path) -> str:
        entry = self._entry(path)
        if entry is None:
            raise FileNotFoundError(f"not in the git index: {path}")
        if entry.mode == _STAGED_SYMLINK_MODE:
            raise OSError("staged entry is a symbolic link; the index snapshot does not follow links")
        if entry.mode not in _STAGED_FILE_MODES:
            raise OSError(f"staged entry is not a regular file (mode {entry.mode})")
        return self._blob(entry.blob).decode("utf-8")

    def _entry(self, path: Path) -> _IndexEntry | None:
        try:
            relative = path.relative_to(self._toplevel)
        except ValueError:
            return None
        return self._entries.get(relative.as_posix())

    def _blob(self, blob: str) -> bytes:
        stdin, stdout = self._blobs.stdin, self._blobs.stdout
        assert stdin is not None and stdout is not None
        stdin.write(f"{blob}\n".encode("ascii"))
        stdin.flush()
        header = stdout.readline().split()
        if len(header) != 3 or header[1] != b"blob":
            raise OSError(f"git cat-file cannot read staged blob {blob}")
        return stdout.read(int(header[2]) + 1)[:-1]


def _git(cwd: Path, *args: str) -> bytes:
    completed = subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=False)
    if completed.returncode != 0:
        raise OSError(completed.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
    return completed.stdout


def lookup_ownership(paths: Sequence[str], cwd: Path, *, staged: bool = False) -> OwnershipLookup:
    """Answer, per path, whether kickstart manages it and whether its managed regions match the render."""
    if not paths:
        raise OwnershipLookupError("pass at least one path to look up")
    if not staged:
        return _lookup(paths, cwd, WORKING_TREE, staged=False)
    with GitIndexReader.open(cwd) as reader:
        return _lookup(paths, cwd, reader, staged=True)


def _lookup(paths: Sequence[str], cwd: Path, reader: ContentReader, *, staged: bool) -> OwnershipLookup:
    locations = [_location(cwd, path) for path in paths]
    roots = [_enclosing_root(location, reader) for location in locations]
    reports = {root: _inspect(root, reader) for root in dict.fromkeys(roots) if root is not None}
    return OwnershipLookup(
        staged,
        tuple(
            _answer(path, location, None if root is None else reports[root])
            for path, location, root in zip(paths, locations, roots, strict=True)
        ),
    )


def _location(cwd: Path, given: str) -> Path:
    # Resolve the parent only: a symlinked file is answered for its own recorded path, not its target.
    absolute = cwd / given
    if absolute.name in {"", ".."}:
        return absolute.resolve()
    return absolute.parent.resolve() / absolute.name


def _enclosing_root(location: Path, reader: ContentReader) -> Path | None:
    for directory in location.parents:
        if reader.is_file(directory / MANIFEST_PATH):
            return directory
    return None


def _inspect(root: Path, reader: ContentReader) -> OwnershipReport:
    try:
        return inspect_ownership(root, reader)
    except OwnershipPlanTargetError as error:
        raise OwnershipLookupError(f"cannot answer for paths under {root / MANIFEST_PATH}: {error}") from error


def _answer(given: str, location: Path, report: OwnershipReport | None) -> PathOwnership:
    if report is None:
        return PathOwnership(
            given, None, None, "unmanaged", "unmanaged", detail="no kickstart manifest encloses this path"
        )
    manifest = report.root / MANIFEST_PATH
    target = location.relative_to(report.root).as_posix()
    if not report.recorded:
        return PathOwnership(
            given,
            manifest,
            target,
            "unmanaged",
            "unmanaged",
            detail="the enclosing manifest records no ownership index; nothing under it is classified",
        )
    entry = next((e for e in report.entries if e.target == target), None)
    if entry is not None:
        return _owned_answer(given, manifest, entry)
    if target in report.seeds:
        return PathOwnership(
            given, manifest, target, "seed", "not-checked", detail="generated once; project-owned and never compared"
        )
    return PathOwnership(
        given, manifest, target, "unmanaged", "unmanaged", detail="the enclosing manifest does not record this path"
    )


def _owned_answer(given: str, manifest: Path, entry: OwnershipEntry) -> PathOwnership:
    classification: PathClassification = "managed-region" if entry.classification == "managed-region" else "structural"
    return PathOwnership(
        given,
        manifest,
        entry.target,
        classification,
        "in-sync" if entry.ok else "drifted",
        entry.check,
        entry.status,
        entry.detail,
        entry.diff,
    )
