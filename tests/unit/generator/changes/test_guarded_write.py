"""Snapshot-guarded writes refuse what they cannot read back unchanged (ENG-944)."""

from pathlib import Path

import pytest

from src.generator.changes import guarded_write
from src.generator.changes.guarded_write import check_snapshot, manifest_path, snapshot_file
from src.utils.errors import GuardedWriteError


def test_manifest_path_refuses_a_missing_or_symlinked_root(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)

    assert manifest_path(real) == real / ".kickstart/scaffold.json"
    for root in (tmp_path / "missing", link):
        with pytest.raises(GuardedWriteError, match="not the original existing directory"):
            manifest_path(root)


def test_snapshot_reports_a_file_it_cannot_read(tmp_path: Path) -> None:
    with pytest.raises(GuardedWriteError, match="cannot read notes.md"):
        snapshot_file(tmp_path / "notes.md", "notes.md")


def test_snapshot_refuses_a_file_that_changes_while_being_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "notes.md"
    path.write_text("one")
    identities = iter([(1, 1, 3, 1), (1, 1, 3, 2)])
    monkeypatch.setattr(guarded_write, "regular_file_identity", lambda path, target: next(identities))

    with pytest.raises(GuardedWriteError, match="changed while planning"):
        snapshot_file(path, "notes.md")


def test_check_reports_a_planned_file_that_disappeared(tmp_path: Path) -> None:
    path = tmp_path / "notes.md"
    path.write_text("one")
    snapshot = snapshot_file(path, "notes.md")
    path.unlink()

    with pytest.raises(GuardedWriteError, match="cannot read notes.md"):
        check_snapshot(snapshot)
