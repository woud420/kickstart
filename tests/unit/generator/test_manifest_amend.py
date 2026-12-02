"""Amending one recorded fact writes only the manifest and the fenced regions rendered from it (ENG-944)."""

from dataclasses import replace
import json
import os
from pathlib import Path

import pytest

from src.generator import manifest_amend
from src.generator.manifest_amend import (
    AMENDABLE_FACTS,
    FactRule,
    amendable_fact,
    apply_amendment,
    describe_value,
    plan_amendment,
)
from src.generator.monorepo import SystemGenerator
from src.generator.scaffold_contract import ScaffoldContract
from src.generator.service import ServiceGenerator
from src.utils.errors import ManifestAmendError

MANIFEST = ".kickstart/scaffold.json"
ARCHITECTURE = "docs/architecture/README.md"


def service(root: Path, name: str = "api", **options: str | bool | None) -> Path:
    ServiceGenerator(name, str(options.pop("lang", "python")), False, {}, root=str(root), **options).create()
    return root / name


def system(root: Path, **options: str | bool) -> Path:
    SystemGenerator("platform", False, {}, root=str(root), **options).create()
    return root / "platform"


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file() and not p.is_symlink()}


def changed(before: dict[str, bytes], after: dict[str, bytes]) -> set[str]:
    assert before.keys() == after.keys()
    return {name for name in before if before[name] != after[name]}


def manifest(root: Path) -> dict:
    return json.loads((root / MANIFEST).read_text())


def save(root: Path, payload: dict) -> None:
    (root / MANIFEST).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def test_unsetting_an_extension_plans_read_only_then_rewrites_only_its_fence(tmp_path: Path) -> None:
    root = service(tmp_path, auth="jwt")
    readme = root / ARCHITECTURE
    readme.write_text(readme.read_text() + "\nOur own notes below the fence.\n")
    before = tree(root)
    plan = plan_amendment(root, "extensions.auth", None)
    assert tree(root) == before
    assert (plan.current, plan.requested) == ("jwt", None)
    assert [(region.target, region.status) for region in plan.regions] == [(ARCHITECTURE, "rerender")]
    assert [snapshot.target for snapshot, _ in plan.writes] == [ARCHITECTURE, MANIFEST]
    assert "-- auth: `jwt`" in plan.diff and '-    "auth": "jwt"' in plan.diff

    assert apply_amendment(plan, expected_sha256=plan.source_sha256) == "applied"
    after = tree(root)
    assert changed(before, after) == {MANIFEST, ARCHITECTURE}
    assert "extensions" in manifest(root) and manifest(root)["extensions"] == {}
    text = readme.read_text()
    assert "Selected Capabilities" not in text
    assert text.endswith("\nOur own notes below the fence.\n")
    old_tail = before[ARCHITECTURE].split(b"<!-- kickstart:end architecture-readme -->")[1]
    assert after[ARCHITECTURE].split(b"<!-- kickstart:end architecture-readme -->")[1] == old_tail
    # Apart from the seed list, the manifest now matches what generation records without the extension.
    fresh = manifest(service(tmp_path / "fresh"))
    assert {**manifest(root), "ownership": None} == {**fresh, "ownership": None}


def test_reapplying_the_same_amendment_is_a_no_op(tmp_path: Path) -> None:
    root = service(tmp_path, auth="jwt")
    assert apply_amendment(plan_amendment(root, "extensions.auth", None)) == "applied"
    settled = tree(root)
    again = plan_amendment(root, "extensions.auth", None)
    assert again.already_current and not again.regions and again.diff == ""
    assert apply_amendment(again) == "unchanged"
    assert tree(root) == settled


def test_setting_an_extension_renders_its_capability(tmp_path: Path) -> None:
    root = service(tmp_path)
    plan = plan_amendment(root, "extensions.database", "sqlite")
    assert apply_amendment(plan) == "applied"
    assert manifest(root)["extensions"] == {"database": "sqlite"}
    assert "- database: `sqlite`" in (root / ARCHITECTURE).read_text()


def test_system_platform_change_writes_only_the_manifest(tmp_path: Path) -> None:
    root = system(tmp_path)
    before = tree(root)
    plan = plan_amendment(root, "execution.platforms", "local")
    assert (plan.current, plan.requested) == (("kubernetes",), ("local",))
    assert plan.regions == ()
    assert apply_amendment(plan) == "applied"
    assert changed(before, tree(root)) == {MANIFEST}
    assert manifest(root)["execution"]["platforms"] == ["local"]


def test_list_values_are_recorded_in_canonical_order(tmp_path: Path) -> None:
    root = system(tmp_path)
    plan = plan_amendment(root, "execution.platforms", "local,kubernetes")
    assert plan.requested == ("kubernetes", "local")
    assert plan_amendment(root, "provider.targets", "cloudflare,aws").requested == ("aws", "cloudflare")
    assert plan_amendment(root, "provider.targets", None).requested == ()


@pytest.mark.parametrize(
    ("fact", "value", "message"),
    [
        ("project.language", "go", "not an amendable fact"),
        ("extensions.auth", "oauth", "unsupported extensions.auth value 'oauth'"),
        ("extensions.cache", "none", "unsupported extensions.cache value 'none'"),
        ("extensions.database", "", "unsupported"),
        ("execution.platforms", "local,kubernetes", "exactly one"),
        ("execution.platforms", "local,local", "repeats"),
        ("execution.platforms", None, "cannot be unset"),
        ("execution.platforms", "cloudflare-workers", "unsupported"),
        ("provider.targets", "aws", "cannot be set"),
    ],
)
def test_invalid_requests_are_refused_without_writing(
    tmp_path: Path, fact: str, value: str | None, message: str
) -> None:
    root = service(tmp_path, auth="jwt")
    before = tree(root)
    with pytest.raises(ManifestAmendError, match=message):
        plan_amendment(root, fact, value)
    assert tree(root) == before


@pytest.mark.parametrize(
    ("options", "fact", "allowed"),
    [
        ({}, "extensions.database", ("postgres", "sqlite")),
        ({"framework": "minimal"}, "extensions.database", ()),
        ({"lang": "rust"}, "extensions.database", ()),
        ({"lang": "rust"}, "extensions.cache", ("redis",)),
        ({"lang": "typescript"}, "extensions.database", ("postgres",)),
        ({"lang": "typescript", "runtime": "cloudflare-workers"}, "extensions.auth", ()),
        ({"lang": "typescript", "runtime": "cloudflare-workers"}, "execution.platforms", ()),
        ({"lang": "typescript", "runtime": "cloudflare-workers"}, "artifacts.kubernetes", ()),
        ({}, "execution.platforms", ("local", "kubernetes")),
        ({}, "artifacts.kubernetes", ("helm",)),
    ],
)
def test_allowed_values_follow_what_the_generator_records(
    tmp_path: Path, options: dict[str, str], fact: str, allowed: tuple[str, ...]
) -> None:
    root = service(tmp_path, **options)
    contract = ScaffoldContract.from_manifest(manifest(root))
    assert amendable_fact(fact).rule(contract).allowed == allowed


def test_values_are_described_for_the_human_report() -> None:
    assert describe_value(None) == "(unset)"
    assert describe_value("jwt") == "jwt"
    assert describe_value(("kubernetes", "local")) == "kubernetes,local"
    assert describe_value(()) == "(none)"


def test_system_rules_cover_compose_only_platforms_and_kubernetes_artifacts(tmp_path: Path) -> None:
    contract = ScaffoldContract.from_manifest(manifest(system(tmp_path)))
    assert amendable_fact("execution.platforms").rule(contract).allowed == ("kubernetes", "cloudflare-workers", "local")
    assert amendable_fact("artifacts.kubernetes").rule(contract).allowed == ("kustomize", "helm")
    assert amendable_fact("provider.targets").rule(contract).allowed == ("aws", "gcp", "cloudflare")


def test_a_value_the_schema_rejects_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = service(tmp_path, lang="typescript", runtime="cloudflare-workers")
    loose = tuple(
        replace(fact, rule=lambda contract: FactRule(("local",), unset=False))
        if fact.name == "execution.platforms"
        else fact
        for fact in AMENDABLE_FACTS
    )
    monkeypatch.setattr(manifest_amend, "AMENDABLE_FACTS", loose)
    before = tree(root)
    with pytest.raises(ManifestAmendError, match="fail schema 4.0 validation"):
        plan_amendment(root, "execution.platforms", "local")
    assert tree(root) == before


def test_legacy_and_invalid_manifests_are_refused(tmp_path: Path) -> None:
    root = service(tmp_path, auth="jwt")
    payload = manifest(root)
    save(root, {**payload, "schema_version": "3.2"})
    with pytest.raises(ManifestAmendError, match="kickstart migrate"):
        plan_amendment(root, "extensions.auth", None)
    save(root, {**payload, "unknown": True})
    with pytest.raises(ManifestAmendError, match="invalid manifest"):
        plan_amendment(root, "extensions.auth", None)
    save(root, {**payload, "schema_version": "9.9"})
    with pytest.raises(ManifestAmendError, match="supports only schema 4.0"):
        plan_amendment(root, "extensions.auth", None)
    (root / MANIFEST).write_bytes(b"{broken")
    with pytest.raises(ManifestAmendError, match="not valid UTF-8 JSON"):
        plan_amendment(root, "extensions.auth", None)
    (root / MANIFEST).write_text("[]\n")
    with pytest.raises(ManifestAmendError, match="not a JSON object"):
        plan_amendment(root, "extensions.auth", None)


def test_symlinked_manifest_is_refused(tmp_path: Path) -> None:
    root = service(tmp_path, auth="jwt")
    real = tmp_path / "elsewhere.json"
    real.write_bytes((root / MANIFEST).read_bytes())
    (root / MANIFEST).unlink()
    (root / MANIFEST).symlink_to(real)
    with pytest.raises(ManifestAmendError, match="symlink"):
        plan_amendment(root, "extensions.auth", None)


@pytest.mark.parametrize(
    ("damage", "status"),
    [
        ("unfence", "unfenced"),
        ("remove", "missing"),
        ("break-marker", "malformed-markers"),
        ("symlink", "unreadable"),
        ("not-utf-8", "unreadable"),
    ],
)
def test_a_dependent_doc_that_cannot_be_rerendered_blocks_every_write(tmp_path: Path, damage: str, status: str) -> None:
    root = service(tmp_path, auth="jwt")
    readme = root / ARCHITECTURE
    text = readme.read_text()
    if damage == "unfence":
        readme.write_text("\n".join(line for line in text.splitlines() if "kickstart:" not in line) + "\n")
    elif damage == "remove":
        readme.unlink()
    elif damage == "break-marker":
        readme.write_text(text.replace("<!-- kickstart:end architecture-readme -->", "<!-- kickstart:end other -->"))
    elif damage == "not-utf-8":
        readme.write_bytes(b"\xff\xfe not text")
    else:
        copy = tmp_path / "README-copy.md"
        copy.write_text(text)
        readme.unlink()
        readme.symlink_to(copy)
    before = tree(root)
    plan = plan_amendment(root, "extensions.auth", None)
    assert plan.blocked
    assert [region.status for region in plan.regions] == [status]
    with pytest.raises(ManifestAmendError, match="blocked"):
        apply_amendment(plan)
    assert tree(root) == before


def test_seed_owned_dependent_doc_is_left_alone(tmp_path: Path) -> None:
    root = service(tmp_path, auth="jwt")
    payload = manifest(root)
    payload["ownership"][ARCHITECTURE] = "seed"
    save(root, payload)
    before = tree(root)
    plan = plan_amendment(root, "extensions.auth", None)
    assert not plan.blocked
    assert [region.status for region in plan.regions] == ["not-managed"]
    assert apply_amendment(plan) == "applied"
    assert changed(before, tree(root)) == {MANIFEST}


def test_unrecorded_ownership_keeps_the_legacy_fence_scope(tmp_path: Path) -> None:
    root = service(tmp_path, auth="jwt")
    payload = manifest(root)
    del payload["ownership"]
    save(root, payload)
    before = tree(root)
    assert apply_amendment(plan_amendment(root, "extensions.auth", None)) == "applied"
    assert changed(before, tree(root)) == {MANIFEST, ARCHITECTURE}


def test_drift_is_overwritten_only_in_dependent_regions_and_shown_in_the_diff(tmp_path: Path) -> None:
    root = service(tmp_path, auth="jwt")
    readme, agents = root / ARCHITECTURE, root / "AGENTS.md"
    readme.write_text(readme.read_text().replace("## Start Here", "## Start Here (hand edit)"))
    agents.write_text(agents.read_text().replace("## Validation", "## Validation (hand edit)"))
    drifted_agents = agents.read_bytes()
    plan = plan_amendment(root, "extensions.auth", None)
    assert "-## Start Here (hand edit)" in plan.diff and "+## Start Here\n" in plan.diff
    apply_amendment(plan)
    assert "(hand edit)" not in readme.read_text()
    assert agents.read_bytes() == drifted_agents


def test_stale_reviewed_hash_and_concurrent_edits_write_nothing(tmp_path: Path) -> None:
    root = service(tmp_path, auth="jwt")
    plan = plan_amendment(root, "extensions.auth", None)
    before = tree(root)
    with pytest.raises(ManifestAmendError, match="reviewed SHA-256"):
        apply_amendment(plan, expected_sha256="0" * 64)
    assert tree(root) == before
    (root / MANIFEST).write_text((root / MANIFEST).read_text() + " ")
    edited = tree(root)
    with pytest.raises(ManifestAmendError, match="changed since planning.*no file was changed"):
        apply_amendment(plan)
    assert tree(root) == edited


def test_reviewed_hash_covers_dependent_docs(tmp_path: Path) -> None:
    root = service(tmp_path, auth="jwt")
    reviewed = plan_amendment(root, "extensions.auth", None).source_sha256
    readme = root / ARCHITECTURE
    readme.write_text(readme.read_text().replace("## Start Here", "## Start Here (late edit)"))
    replanned = plan_amendment(root, "extensions.auth", None)
    assert replanned.source_sha256 != reviewed
    with pytest.raises(ManifestAmendError, match="reviewed SHA-256"):
        apply_amendment(replanned, expected_sha256=reviewed)


def test_interrupted_apply_keeps_the_old_fact_and_rerunning_converges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = service(tmp_path, auth="jwt")
    original_manifest = (root / MANIFEST).read_bytes()
    replace_file = os.replace

    def fail_on_manifest(source: str, target: Path) -> None:
        if str(target).endswith("scaffold.json"):
            raise PermissionError("test denied")
        replace_file(source, target)

    monkeypatch.setattr(os, "replace", fail_on_manifest)
    with pytest.raises(ManifestAmendError, match=f"already re-rendered {ARCHITECTURE}.*rerun the same command"):
        apply_amendment(plan_amendment(root, "extensions.auth", None))
    assert (root / MANIFEST).read_bytes() == original_manifest
    assert not list(root.rglob(".kickstart-amend-*"))
    monkeypatch.setattr(os, "replace", replace_file)
    resumed = plan_amendment(root, "extensions.auth", None)
    assert [region.status for region in resumed.regions] == ["current"]
    assert [snapshot.target for snapshot, _ in resumed.writes] == [MANIFEST]
    assert apply_amendment(resumed) == "applied"
    assert manifest(root)["extensions"] == {}


def test_rerendered_doc_keeps_its_permissions(tmp_path: Path) -> None:
    root = service(tmp_path, auth="jwt")
    (root / ARCHITECTURE).chmod(0o640)
    apply_amendment(plan_amendment(root, "extensions.auth", None))
    assert (root / ARCHITECTURE).stat().st_mode & 0o777 == 0o640


def test_json_report_names_the_fact_regions_writes_and_digest(tmp_path: Path) -> None:
    root = service(tmp_path, auth="jwt")
    plan = plan_amendment(root, "extensions.auth", None)
    report = json.loads(plan.to_json("planned"))
    assert report["fact"] == "extensions.auth"
    assert (report["current"], report["requested"], report["ready"], report["action"]) == ("jwt", None, True, "planned")
    assert report["writes"] == [ARCHITECTURE, MANIFEST]
    assert report["regions"] == [
        {"artifact": "architecture-readme", "target": ARCHITECTURE, "status": "rerender", "detail": ""}
    ]
    assert report["source_sha256"] == plan.source_sha256 and report["diff"] == plan.diff
    platforms = json.loads(plan_amendment(system(tmp_path), "execution.platforms", "local").to_json("planned"))
    assert (platforms["current"], platforms["requested"]) == (["kubernetes"], ["local"])
