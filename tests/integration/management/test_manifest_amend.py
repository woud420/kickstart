"""`kickstart amend` through the user-facing CLI on freshly generated projects (ENG-944)."""

import json
from pathlib import Path

import pytest

from src.generator.manifest.managed_artifacts import ALL_MANAGED_DOCS
from src.generator.managed_docs.markers import find_fenced_region
from tests.integration.conftest import KickstartRunner

MANIFEST = ".kickstart/scaffold.json"
ARCHITECTURE = "docs/architecture/README.md"
FENCE_IDS = {artifact.target: artifact.id for artifact in ALL_MANAGED_DOCS}

CASES = [
    pytest.param(
        ("service", "--lang", "python", "--auth", "jwt"),
        ("--unset", "extensions.auth"),
        {MANIFEST, ARCHITECTURE},
        id="service-drops-auth",
    ),
    pytest.param(
        ("service", "--lang", "typescript", "--database", "postgres", "--auth", "jwt"),
        ("--unset", "extensions.database"),
        {MANIFEST, ARCHITECTURE},
        id="typescript-service-drops-database",
    ),
    pytest.param(
        ("system", "--runtime", "kubernetes"),
        ("--set", "execution.platforms=local"),
        {MANIFEST},
        id="system-runs-compose-only",
    ),
    pytest.param(
        ("system", "--runtime", "hybrid"),
        ("--set", "execution.platforms=kubernetes"),
        {MANIFEST},
        id="system-drops-workers",
    ),
]


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def outside_fence(target: str, content: bytes) -> bytes:
    text = content.decode("utf-8")
    region = find_fenced_region(text, FENCE_IDS[target])
    assert region is not None, target
    return (text[: region.inner_start] + text[region.inner_end :]).encode("utf-8")


@pytest.mark.parametrize(("create", "amendment", "expected_changes"), CASES)
def test_amend_plans_read_only_then_rewrites_only_the_manifest_and_dependent_fences(
    create: tuple[str, ...],
    amendment: tuple[str, ...],
    expected_changes: set[str],
    kickstart_run: KickstartRunner,
    repo_root: Path,
    tmp_path: Path,
) -> None:
    def run(*args: str) -> tuple[int, str]:
        result = kickstart_run(*args, cwd=repo_root, capture_output=True, text=True)
        return result.returncode, str(result.stdout) + str(result.stderr)

    code, output = run("create", create[0], "amended", *create[1:], "--root", str(tmp_path))
    assert code == 0, output
    root = tmp_path / "amended"
    before = tree(root)

    code, output = run("amend", str(root), *amendment, "--json")
    assert code == 0, output
    plan = json.loads(output)
    assert (plan["action"], plan["ready"]) == ("planned", True)
    assert set(plan["writes"]) == expected_changes
    assert tree(root) == before

    code, output = run("amend", str(root), *amendment, "--apply", "--expected-sha256", plan["source_sha256"], "--json")
    assert code == 0, output
    assert json.loads(output)["action"] == "applied"
    after = tree(root)
    assert after.keys() == before.keys()
    assert {name for name in before if before[name] != after[name]} == expected_changes
    for target in expected_changes - {MANIFEST}:
        assert outside_fence(target, after[target]) == outside_fence(target, before[target])

    for command in ("plan", "drift"):
        code, output = run(command, str(root))
        assert code == 0, output
    code, output = run("amend", str(root), *amendment, "--apply", "--json")
    assert code == 0, output
    assert json.loads(output)["action"] == "unchanged"
    assert tree(root) == after
