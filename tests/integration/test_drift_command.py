"""Drift findings are shared by the standalone command and adoption check."""

import json
import shutil
from pathlib import Path

import pytest

from tests.integration.conftest import KickstartRunner


def _tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def _record_jwt(project: Path) -> None:
    path = project / ".kickstart/scaffold.json"
    manifest = json.loads(path.read_text())
    manifest["extensions"]["auth"] = "jwt"
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def _remove_infrastructure(project: Path) -> None:
    shutil.rmtree(project / "infra/terraform")
    shutil.rmtree(project / "infra/k8s")


@pytest.mark.parametrize(
    ("create", "falsify", "unsupported"),
    [
        (
            ("service", "demo-api", "--lang", "python"),
            _record_jwt,
            {("extensions.auth", "jwt")},
        ),
        (
            ("system", "demo-sys", "--cloud", "none"),
            _remove_infrastructure,
            {
                ("artifacts.iac", "terraform"),
                ("artifacts.kubernetes", "kustomize"),
                ("execution.platforms", "kubernetes"),
            },
        ),
    ],
    ids=["service-records-jwt", "system-without-infra"],
)
def test_recorded_facts_without_evidence_fail_drift_and_adoption(
    kickstart_run: KickstartRunner, repo_root: Path, tmp_path: Path, create, falsify, unsupported
) -> None:
    created = kickstart_run("create", *create, "--root", str(tmp_path), cwd=repo_root, capture_output=True, text=True)
    assert created.returncode == 0, created.stdout + created.stderr
    project = tmp_path / create[1]
    falsify(project)
    before = _tree(project)

    drift = kickstart_run("drift", str(project), "--json", cwd=repo_root, capture_output=True, text=True)
    adopted = kickstart_run("adopt", str(project), "--check", "--json", cwd=repo_root, capture_output=True, text=True)

    assert drift.returncode == adopted.returncode == 1, drift.stdout + adopted.stdout
    facts = json.loads(drift.stdout)["facts"]
    assert {(f["fact"], f["value"]) for f in facts if f["status"] == "unsupported"} == unsupported
    assert all(f["expected"] for f in facts if f["status"] == "unsupported")
    assert json.loads(adopted.stdout)["drift"]["facts"] == facts
    assert _tree(project) == before


def test_drift_checks_a_fresh_scaffold_without_writing(
    kickstart_run: KickstartRunner, repo_root: Path, tmp_path: Path
) -> None:
    created = kickstart_run(
        "create",
        "service",
        "drift-api",
        "--lang",
        "python",
        "--root",
        str(tmp_path),
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    assert created.returncode == 0, created.stdout + created.stderr
    project = tmp_path / "drift-api"
    before = {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}

    completed = kickstart_run("drift", str(project), "--json", cwd=repo_root, capture_output=True, text=True)

    assert completed.returncode == 0, completed.stdout + completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["in_sync"] and payload["recorded"]
    assert {e["class"] for e in payload["entries"]} == {"scaffold", "docs", "ci", "artifact"}
    assert payload["seeds_excluded"] > 0
    assert before == {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}
