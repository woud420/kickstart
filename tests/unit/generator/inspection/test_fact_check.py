"""Recorded manifest facts need existence evidence; unknown values fall through."""

from dataclasses import replace
import json
import re
import shutil
from pathlib import Path

import pytest

import src.generator.inspection.drift as drift

from src.generator.inspection.adoption import inspect_repo
from src.generator.inspection.drift import inspect_drift
from src.generator.inspection.fact_check import inspect_facts, recorded_facts
from src.generator.inspection.fact_rules import FACT_RULES, UNCHECKED_FIELDS
from src.generator.manifest.scaffold_contract import MANIFEST_PATH, ScaffoldArtifacts, ScaffoldContract
from src.generator.service import ServiceGenerator
from src.generator.system import SystemGenerator
from src.utils.errors import DriftTargetError


REPO_ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture
def service(tmp_path: Path) -> Path:
    ServiceGenerator("api", "python", False, {}, root=str(tmp_path)).create()
    return tmp_path / "api"


@pytest.fixture
def system(tmp_path: Path) -> Path:
    SystemGenerator("platform", False, {}, root=str(tmp_path), cloud="none").create()
    return tmp_path / "platform"


def _edit_manifest(root: Path, edit) -> None:
    path = root / MANIFEST_PATH
    manifest = json.loads(path.read_text())
    edit(manifest)
    path.write_text(json.dumps(manifest))


def _record_jwt(root: Path) -> None:
    _edit_manifest(root, lambda manifest: manifest["extensions"].update(auth="jwt"))


def _facts(root: Path):
    return {(fact.fact, fact.value): fact for fact in inspect_drift(root).facts}


def _tree(root: Path) -> dict[str, bytes]:
    return {str(path.relative_to(root)): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def test_rule_table_is_closed_typed_and_unambiguous() -> None:
    keys = [(rule.fact, rule.value) for rule in FACT_RULES]
    assert len(keys) == len(set(keys))
    for rule in FACT_RULES:
        assert rule.fact.split(".")[0] in {"extensions", "artifacts", "execution"}, rule
        assert rule.evidence, rule
        for item in rule.evidence:
            if item.kind == "dependency":
                assert item.target == item.target.lower() and "_" not in item.target, item


def test_drift_contract_documents_every_rule_and_every_unchecked_field() -> None:
    contract = (REPO_ROOT / "docs/contracts/scaffold-drift.md").read_text(encoding="utf-8")
    for rule in FACT_RULES:
        assert re.search(rf"`{re.escape(rule.fact)}`[^\n]*`{re.escape(rule.value)}`", contract), rule
        for item in rule.evidence:
            assert f"`{item.target}`" in contract, item
    for field in UNCHECKED_FIELDS:
        assert f"`{field}`" in contract, field


def test_service_recording_jwt_without_dependency_or_code_is_unsupported(service: Path) -> None:
    _record_jwt(service)
    before = _tree(service)

    report = inspect_drift(service)

    finding = next(fact for fact in report.facts if fact.fact == "extensions.auth")
    assert (finding.value, finding.status) == ("jwt", "unsupported")
    assert {item.describe() for item in finding.expected} >= {"dependency python-jose", "path src/handler/auth.py"}
    assert not report.in_sync and report.recorded
    adopted = inspect_repo(service)
    assert not adopted.complete and adopted.achieved_level == adopted.claimed_level == "managed"
    assert _tree(service) == before


@pytest.mark.parametrize(
    "manifest,text",
    [
        ("requirements.txt", "fastapi>=0.124\npython-jose[cryptography]>=3.5,<4  # auth\n"),
        ("requirements-auth.txt", "PyJWT==2.10\n"),
        ("pyproject.toml", '[project]\nname = "api"\ndependencies = ["Python_Jose[cryptography]>=3.5"]\n'),
        ("pyproject.toml", '[project]\nname = "api"\n[dependency-groups]\nauth = ["pyjwt>=2"]\n'),
        ("pyproject.toml", '[tool.poetry.group.auth.dependencies]\nauthlib = "^1"\n'),
        ("Cargo.toml", '[package]\nname = "api"\n[dependencies]\njsonwebtoken = "9"\n'),
        ("Cargo.toml", '[target.\'cfg(unix)\'.dependencies]\ntoken = { package = "jsonwebtoken", version = "9" }\n'),
        ("package.json", '{"devDependencies": {"jose": "^6"}}'),
        ("go.mod", "module api\n\nrequire (\n\tgithub.com/golang-jwt/jwt/v5 v5.2.1 // indirect\n)\n"),
        ("go.mod", "module api\n\nrequire github.com/golang-jwt/jwt/v5 v5.2.1\n"),
    ],
)
def test_any_dependency_manifest_supports_the_fact(service: Path, manifest: str, text: str) -> None:
    _record_jwt(service)
    (service / manifest).write_text(text)

    finding = _facts(service)[("extensions.auth", "jwt")]

    assert finding.status == "supported", finding.detail
    assert "dependency" in finding.detail


def test_code_path_alone_supports_the_fact(service: Path) -> None:
    _record_jwt(service)
    (service / "src/handler").mkdir(parents=True, exist_ok=True)
    (service / "src/handler/auth.py").write_text("")

    assert _facts(service)[("extensions.auth", "jwt")].detail == "found path src/handler/auth.py"


def test_unreadable_dependency_manifest_does_not_become_a_finding(service: Path) -> None:
    _record_jwt(service)
    (service / "pyproject.toml").write_text("[project\n")

    finding = _facts(service)[("extensions.auth", "jwt")]

    assert finding.status == "unchecked"
    assert "pyproject.toml" in finding.detail


def test_evidence_outside_the_root_is_not_followed(service: Path, tmp_path: Path) -> None:
    _record_jwt(service)
    outside = tmp_path / "outside-requirements.txt"
    outside.write_text("python-jose\n")
    requirements = service / "requirements.txt"
    requirements.symlink_to(outside)

    finding = _facts(service)[("extensions.auth", "jwt")]

    assert finding.status == "unchecked"
    assert "requirements.txt" in finding.detail


def test_evidence_path_linked_outside_the_root_is_unchecked(system: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside-terraform"
    shutil.move(system / "infra/terraform", outside)
    (system / "infra/terraform").symlink_to(outside, target_is_directory=True)

    finding = _facts(system)[("artifacts.iac", "terraform")]

    assert finding.status == "unchecked"
    assert finding.detail == "absence not established; unreadable: infra/terraform/"


@pytest.mark.parametrize("change", ["outside-link", "invalid json"])
def test_manifest_changed_after_ownership_inspection_is_a_usage_error(
    service: Path, tmp_path: Path, monkeypatch, change: str
) -> None:
    original = drift.inspect_ownership

    def changed_manifest(root: Path):
        report = original(root)
        path = root / MANIFEST_PATH
        if change == "outside-link":
            outside = tmp_path / "outside.json"
            outside.write_bytes(path.read_bytes())
            path.unlink()
            path.symlink_to(outside)
        else:
            path.write_text("invalid json")
        return report

    monkeypatch.setattr(drift, "inspect_ownership", changed_manifest)

    with pytest.raises(DriftTargetError, match="outside" if change == "outside-link" else "recorded facts"):
        inspect_drift(service)


def test_system_without_terraform_or_kustomize_reports_each_fact(system: Path) -> None:
    shutil.rmtree(system / "infra/terraform")
    shutil.rmtree(system / "infra/k8s")
    before = _tree(system)

    facts = _facts(system)

    assert facts[("artifacts.iac", "terraform")].status == "unsupported"
    assert facts[("artifacts.kubernetes", "kustomize")].status == "unsupported"
    assert facts[("execution.platforms", "kubernetes")].status == "unsupported"
    assert facts[("artifacts.local", "compose")].status == "supported"
    assert not inspect_repo(system).complete
    assert _tree(system) == before


def test_unknown_values_and_unruled_platforms_are_unchecked_not_findings(system: Path) -> None:
    def local_profile(manifest) -> None:
        manifest["execution"]["platforms"] = ["local"]
        manifest["artifacts"] = {"local": "compose", "ci": "github-actions", "iac": "pulumi"}

    _edit_manifest(system, local_profile)

    report = inspect_drift(system)

    assert report.in_sync, [fact.payload() for fact in report.facts]
    statuses = {(fact.fact, fact.value): fact.status for fact in report.facts}
    assert statuses[("artifacts.iac", "pulumi")] == statuses[("execution.platforms", "local")] == "unchecked"


def test_facts_follow_manifest_order_and_skip_absent_values() -> None:
    contract = ScaffoldContract(
        project_kind="service",
        execution_models=("container",),
        runtime_platforms=("kubernetes", "local"),
        artifacts=ScaffoldArtifacts(image="dockerfile", kubernetes="helm"),
    )
    assert recorded_facts(contract) == (
        ("artifacts.image", "dockerfile"),
        ("artifacts.kubernetes", "helm"),
        ("execution.platforms", "kubernetes"),
        ("execution.platforms", "local"),
    )


def test_unrecorded_ownership_still_checks_facts(service: Path) -> None:
    _record_jwt(service)
    _edit_manifest(service, lambda manifest: manifest.pop("ownership"))

    report = inspect_drift(service)

    assert not report.recorded and not report.entries
    assert not report.facts_ok
    adopted = inspect_repo(service)
    assert not adopted.complete and adopted.drift is not None and not adopted.drift.recorded


@pytest.mark.parametrize("schema", ["3.0", "3.1", "3.2"])
def test_legacy_manifest_extensions_are_checked(service: Path, schema: str) -> None:
    contract = ScaffoldContract.from_manifest(json.loads((service / MANIFEST_PATH).read_text()))
    legacy = replace(
        contract,
        schema_version=schema,
        ownership=None,
        service_extensions=replace(contract.service_extensions, auth="jwt"),
    )
    (service / MANIFEST_PATH).write_text(legacy.manifest_json("api"))

    assert json.loads((service / MANIFEST_PATH).read_text())["capabilities"]["service_extensions"] == {"auth": "jwt"}
    report = inspect_drift(service)
    assert not report.recorded
    assert [fact.status for fact in report.facts if fact.fact == "extensions.auth"] == ["unsupported"]
    assert not inspect_repo(service).complete


def test_fresh_service_dependency_manifests_are_not_read_without_dependency_rules(service: Path, monkeypatch) -> None:
    read = Path.read_text

    def guarded(path: Path, *args, **kwargs):
        if path.name in {"requirements.txt", "pyproject.toml"}:
            raise AssertionError("dependency manifests read without a dependency rule")
        return read(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guarded)
    contract = ScaffoldContract.from_manifest(json.loads(read(service / MANIFEST_PATH)))

    assert all(fact.ok for fact in inspect_facts(service, contract))
