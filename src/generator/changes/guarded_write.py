"""Snapshot-guarded file replacement shared by kickstart's explicit write commands.

A plan captures every file it may rewrite as a ``FileSnapshot``: the bytes it
read and the file's lstat identity. Applying checks that snapshot before
preparing a temporary file and again immediately before an atomic
``os.replace``, so a concurrent edit is preserved and needs a new plan. Only
regular files are captured; symlinks are refused. The replacement keeps the
original permission bits, and the temporary file is removed on failure.
"""

import os
import stat
import tempfile
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from src.generator.manifest.manifest_types import MANIFEST_PATH
from src.utils.errors import GuardedWriteError

FileIdentity = tuple[int, int, int, int]


def manifest_path(root: Path) -> Path:
    """Return the manifest path of a resolved project root, refusing a symlinked ``.kickstart``."""
    if not root.is_dir() or root.resolve() != root:
        raise GuardedWriteError(f"target '{root}' is not the original existing directory")
    if (root / ".kickstart").is_symlink():
        raise GuardedWriteError("refusing a symlinked .kickstart directory")
    return root / MANIFEST_PATH


@dataclass(frozen=True)
class FileSnapshot:
    """The bytes and identity of one file as a plan read it."""

    target: str
    path: Path
    identity: FileIdentity
    content: bytes = field(repr=False)


def regular_file_identity(path: Path, target: str) -> FileIdentity:
    """Return the lstat identity of a regular file, refusing symlinks and other types."""
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise GuardedWriteError(f"{target} is not a regular file; symlinks are refused")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def snapshot_file(path: Path, target: str) -> FileSnapshot:
    """Read a regular file and its identity, failing if it changes while being read."""
    try:
        identity = regular_file_identity(path, target)
        content = path.read_bytes()
        if regular_file_identity(path, target) != identity:
            raise GuardedWriteError(f"{target} changed while planning; make a new plan")
    except OSError as error:
        raise GuardedWriteError(f"cannot read {target}: {error}") from error
    return FileSnapshot(target, path, identity, content)


def check_snapshot(snapshot: FileSnapshot) -> None:
    """Fail unless the file still has the identity and bytes the plan read."""
    try:
        identity = regular_file_identity(snapshot.path, snapshot.target)
        if identity == snapshot.identity and snapshot.path.read_bytes() == snapshot.content:
            return
    except GuardedWriteError as error:
        raise GuardedWriteError(f"{error}; make a new plan") from error
    except OSError as error:
        raise GuardedWriteError(f"cannot read {snapshot.target}: {error}; make a new plan") from error
    raise GuardedWriteError(f"{snapshot.target} changed since planning; make a new plan")


def replace_snapshot(
    snapshot: FileSnapshot, content: bytes, *, temp_prefix: str, before_replace: Callable[[], None] | None = None
) -> Literal["applied", "unchanged"]:
    """Recheck the file and any separate authorization after staging, immediately before replacement."""
    path = snapshot.path
    temporary: Path | None = None
    try:
        identity = regular_file_identity(path, snapshot.target)
        current = path.read_bytes()
        if current == content:
            return "unchanged"
        if identity != snapshot.identity or current != snapshot.content:
            raise GuardedWriteError(f"{snapshot.target} changed since planning; make a new plan")
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=temp_prefix, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, stat.S_IMODE(path.stat().st_mode))
        check_snapshot(snapshot)
        if before_replace is not None:
            before_replace()
        os.replace(temporary, path)
    except OSError as error:
        raise GuardedWriteError(f"cannot replace {snapshot.target}: {error}") from error
    finally:
        if temporary is not None:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
    return "applied"
