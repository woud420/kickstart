"""Every generated scaffold satisfies its own adoption check.

docs/scaffold-contract.md, STANDARD_ARTIFACTS in src/generator/adoption.py,
and what generators actually emit are three descriptions of the same ENG-9
baseline. This test pins the round trip so the three legs cannot drift
apart silently: each scaffold in the widest generation matrix the suite and
evals already use (plus every remaining kind, language, runtime, extension,
`--helm` and system profile) is generated into a temp directory and must report
`complete: true` from the same read-only check that `kickstart adopt --check`
runs, with every recorded manifest fact backed by repository evidence.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.bootstrap_eval import DEFAULT_CASES as BOOTSTRAP_CASES
from scripts.token_savings_eval import DEFAULT_CASES as TOKEN_SAVINGS_CASES
from src.generator.adoption import inspect_repo
from tests.integration.conftest import KickstartRunner
from tests.integration.test_scaffold_determinism import DETERMINISM_CASES

ROUNDTRIP_CASES = (
    ("python-service", ("create", "service", "api", "--lang", "python")),
    ("typescript-worker", ("create", "service", "edge", "--lang", "typescript", "--runtime", "cloudflare-workers")),
    ("python-lib", ("create", "lib", "shared-models", "--lang", "python")),
    ("rust-cli", ("create", "cli", "ops-tool", "--lang", "rust")),
    ("frontend", ("create", "frontend", "web-app")),
    ("aws-kubernetes-system", ("create", "system", "platform", "--cloud", "aws", "--runtime", "kubernetes", "--knowledge", "none")),
)

# Combinations no other matrix generates.
COVERAGE_CASES = (
    ("rust-lib", ("create", "lib", "core-lib", "--lang", "rust")),
    ("typescript-cli", ("create", "cli", "ts-tool", "--lang", "typescript")),
    ("typescript-service", ("create", "service", "ts-api", "--lang", "typescript")),
    ("rust-service-extensions", ("create", "service", "rs-api", "--lang", "rust", "--cache", "redis", "--auth", "jwt")),
    ("rust-worker", ("create", "service", "rs-edge", "--lang", "rust", "--runtime", "cloudflare-workers")),
    ("python-service-helm", ("create", "service", "charted", "--lang", "python", "--helm")),
    ("kubernetes-helm-system", ("create", "system", "helm-platform", "--helm")),
    (
        "cloudflare-workers-system",
        ("create", "system", "edge-platform", "--cloud", "cloudflare", "--runtime", "cloudflare-workers"),
    ),
    (
        "hybrid-system",
        ("create", "system", "hybrid-platform", "--cloud", "gcp", "--runtime", "hybrid", "--knowledge", "backstage"),
    ),
    (
        "hybrid-helm-system",
        ("create", "system", "hybrid-helm", "--runtime", "hybrid", "--helm", "--knowledge", "obsidian"),
    ),
    (
        "local-bun-turbo-system",
        ("create", "system", "local-platform", "--cloud", "none", "--workspace-tooling", "bun-turbo")
        + ("--knowledge", "both"),
    ),
)

# Recorded values no file distinguishes; the drift contract documents them as not checked.
UNRULED_FACTS = frozenset(
    {("execution.platforms", "local"), ("execution.platforms", "none"), ("execution.platforms", "static-host")}
)


def _matrix() -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Union of every existing generation matrix, deduplicated by options (names differ)."""
    sources = (
        ("roundtrip", ROUNDTRIP_CASES),
        ("determinism", DETERMINISM_CASES),
        ("bootstrap", tuple((case.slug, case.args) for case in BOOTSTRAP_CASES)),
        ("token-savings", tuple((case.slug, case.args) for case in TOKEN_SAVINGS_CASES)),
        ("coverage", COVERAGE_CASES),
    )
    cases: dict[tuple[str, ...], tuple[str, tuple[str, ...]]] = {}
    for source, source_cases in sources:
        for slug, args in source_cases:
            cases.setdefault((*args[:2], *args[3:]), (f"{source}-{slug}", args))
    return tuple(cases.values())


MATRIX = _matrix()


@pytest.mark.parametrize(("slug", "args"), MATRIX, ids=[case[0] for case in MATRIX])
def test_generated_scaffold_passes_adoption_check(
    slug: str,
    args: tuple[str, ...],
    kickstart_run: KickstartRunner,
    repo_root: Path,
    tmp_path: Path,
) -> None:
    completed = kickstart_run(*args, "--root", str(tmp_path), cwd=repo_root, capture_output=True, text=True)
    assert completed.returncode == 0, f"{slug} generation failed: {completed.stdout}{completed.stderr}"

    project_name = args[2]
    report = inspect_repo(tmp_path / project_name)

    incomplete = [artifact for artifact in report.artifacts if not artifact.ok]
    details = ", ".join(f"{artifact.path}: {artifact.issue or 'missing'}" for artifact in incomplete)
    assert report.complete, f"{slug} scaffold fails its own adoption check: {details}"

    assert report.drift is not None and report.drift.facts, f"{slug} recorded no checkable facts"
    for fact in report.drift.facts:
        if fact.status == "supported":
            continue
        assert fact.status == "unchecked" and not fact.expected, f"{slug}: {fact.payload()}"
        assert (fact.fact, fact.value) in UNRULED_FACTS, f"{slug} recorded a value without an evidence rule: {fact}"
