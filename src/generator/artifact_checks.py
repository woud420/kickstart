"""Shared structural facts for read-only managed-artifact consumers."""

from pathlib import Path
import re
from typing import Protocol


class ContentReader(Protocol):
    """Where read-only inspection reads project files from: the working tree or a staged snapshot.

    `read_text` raises `OSError` or `UnicodeDecodeError` like `Path.read_text`.
    """

    def is_file(self, path: Path) -> bool: ...

    def read_text(self, path: Path) -> str: ...


class WorkingTreeReader:
    def is_file(self, path: Path) -> bool:
        return path.is_file()

    def read_text(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")


WORKING_TREE = WorkingTreeReader()


def owned_target(root: Path, relative: str) -> Path | None:
    path = root / relative
    try:
        return path if path.resolve(strict=path.is_symlink()).is_relative_to(root) else None
    except (OSError, RuntimeError):
        return None


def has_check_target(text: str) -> bool:
    """Recognize a literal target declaration without interpreting Make recipes."""
    return (
        re.search(r"^(?!\t)[ ]*(?:[^:\s#=$]+[ \t]+)*check(?:[ \t]+[^:\s#=$]+)*[ \t]*:(?!:*=)", text, re.MULTILINE)
        is not None
    )
