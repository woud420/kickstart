"""Ownership changes after adopt has passed preflight (ENG-1084)."""

import os
from pathlib import Path

import pytest

from src.generator.changes.region_rerender import apply_rerender, plan_rerender
from src.utils.errors import RegionRerenderError
from tests.unit.cli.test_ideas_category_upgrade import DOCS_INDEX, IDEAS, pre_change_repo
from tests.unit.generator.changes.test_region_rerender import (
    ARCHITECTURE,
    MANIFEST,
    legacy_readme,
    manifest,
    save,
    service,
)


def test_revoking_the_next_region_after_a_write_stops_apply(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = service(tmp_path)
    agents, readme = root / "AGENTS.md", root / ARCHITECTURE
    agents.write_text(agents.read_text().replace("## Validation", "## Validation (hand edit)"))
    legacy = legacy_readme(readme.read_text())
    readme.write_text(legacy)
    report = plan_rerender(root)
    assert report.writes == ("AGENTS.md", ARCHITECTURE)
    replace_file = os.replace

    def revoke_after_first(source: Path, target: Path) -> None:
        replace_file(source, target)
        if target == agents:
            payload = manifest(root)
            payload["ownership"][ARCHITECTURE] = "seed"
            save(root, payload)

    monkeypatch.setattr(os, "replace", revoke_after_first)
    with pytest.raises(RegionRerenderError, match="make a new plan; already re-rendered AGENTS.md"):
        apply_rerender(report)
    assert readme.read_text() == legacy
    assert plan_rerender(root).writes == ()
    assert not list(root.rglob(".kickstart-adopt-*"))


def test_revocation_while_preparing_a_replacement_prevents_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = service(tmp_path)
    agents = root / "AGENTS.md"
    agents.write_text(agents.read_text().replace("## Validation", "## Validation (hand edit)"))
    original = agents.read_bytes()
    report = plan_rerender(root)
    sync = os.fsync

    def revoke_after_sync(fd: int) -> None:
        sync(fd)
        payload = manifest(root)
        payload["ownership"]["AGENTS.md"] = "seed"
        save(root, payload)

    monkeypatch.setattr(os, "fsync", revoke_after_sync)
    with pytest.raises(RegionRerenderError, match="make a new plan; no file was changed"):
        apply_rerender(report)
    assert agents.read_bytes() == original
    assert not list(root.rglob(".kickstart-adopt-*"))


@pytest.mark.parametrize("ownership", [True, False])
def test_ownership_change_during_creation_rolls_back_the_unit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ownership: bool
) -> None:
    root = pre_change_repo(tmp_path, ownership=ownership, regions=False)
    report = plan_rerender(root)
    payload = manifest(root)
    payload.setdefault("ownership", {})[IDEAS] = "seed"
    mkdir = Path.mkdir

    def revoke_after_mkdir(path: Path) -> None:
        mkdir(path)
        assert path == root / "docs/ideas" and (root / DOCS_INDEX).is_file()
        save(root, payload)

    monkeypatch.setattr(Path, "mkdir", revoke_after_mkdir)
    with pytest.raises(RegionRerenderError, match="make a new plan.*removed every doc and directory") as raised:
        apply_rerender(report)
    assert "is unchanged" not in str(raised.value)
    assert manifest(root) == payload
    assert not (root / DOCS_INDEX).exists() and not (root / "docs/ideas").exists()


def test_symlinked_manifest_directory_during_recording_rolls_back_created_docs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = pre_change_repo(tmp_path, regions=False)
    report = plan_rerender(root)
    original = (root / MANIFEST).read_bytes()
    sync = os.fsync

    def link_after_sync(fd: int) -> None:
        sync(fd)
        directory = root / ".kickstart"
        original_dir = directory.rename(tmp_path / "original")
        directory.symlink_to(original_dir, target_is_directory=True)

    monkeypatch.setattr(os, "fsync", link_after_sync)
    with pytest.raises(RegionRerenderError, match="symlinked .kickstart directory; make a new plan"):
        apply_rerender(report)
    assert (tmp_path / "original/scaffold.json").read_bytes() == original
    assert not (root / DOCS_INDEX).exists() and not (root / "docs/ideas").exists()
    assert not list((tmp_path / "original").glob(".kickstart-adopt-*"))
