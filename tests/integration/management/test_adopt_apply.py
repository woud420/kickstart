"""`kickstart adopt` brings a repository written by an older kickstart to the current standard, end to end."""

import json
from pathlib import Path

import pytest

from tests.integration.conftest import KickstartRunner
from tests.unit.generator.changes.test_region_rerender import ARCHITECTURE, layout_entries, legacy_readme


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("create", [("service", "--lang", "python"), ("system",)], ids=["service", "system"])
def test_adopt_previews_then_applies_the_architecture_readme_upgrade(
    create: tuple[str, ...], kickstart_run: KickstartRunner, repo_root: Path, tmp_path: Path
) -> None:
    def run(*args: str) -> tuple[int, str]:
        result = kickstart_run(*args, cwd=repo_root, capture_output=True, text=True)
        return result.returncode, str(result.stdout) + str(result.stderr)

    code, output = run("create", create[0], "aged", *create[1:], "--root", str(tmp_path))
    assert code == 0, output
    root = tmp_path / "aged"
    readme = root / ARCHITECTURE
    current = readme.read_bytes()
    readme.write_text(legacy_readme(current.decode()))
    entries = layout_entries(readme.read_text())
    for command in ("plan", "drift"):
        assert run(command, str(root))[0] == 1
    before = tree(root)

    code, output = run("adopt", str(root))
    assert code == 0, output
    assert "Ready; pass --apply" in output
    assert tree(root) == before

    code, output = run("adopt", str(root), "--apply", "--json")
    assert code == 0, output
    report = json.loads(output)
    assert (report["mode"], report["complete"], report["writes"]) == ("apply", True, [ARCHITECTURE])
    after = tree(root)
    assert after.keys() == before.keys()
    assert {name for name in before if before[name] != after[name]} == {ARCHITECTURE}
    assert readme.read_bytes() == current
    assert layout_entries(readme.read_text().partition("<!-- kickstart:end architecture-readme -->")[2]) == entries
    for args in (("plan",), ("drift",), ("adopt", "--check")):
        code, output = run(args[0], str(root), *args[1:])
        assert code == 0, output

    code, output = run("adopt", str(root), "--apply", "--json")
    assert code == 0, output
    assert json.loads(output)["writes"] == []
    assert tree(root) == after
