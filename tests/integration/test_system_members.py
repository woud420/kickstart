"""Projects created inside a system's component slots are wired into the system root."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from src.generator.system_membership import LEGACY_SYSTEM_VALIDATION

GITHUB_DIR = ".github"
MEMBER_SETUP_LANGUAGES = ("python", "typescript", "rust", "go", "cpp")


def _make(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["make", "--no-print-directory", *args], cwd=root, capture_output=True, text=True)


def _create(kickstart_run, *args: str) -> subprocess.CompletedProcess[str]:
    return kickstart_run("create", *args, capture_output=True, text=True)


@pytest.fixture
def system_root(kickstart_run, tmp_path: Path) -> Path:
    created = _create(kickstart_run, "system", "demo-sys", "--runtime", "local", "--root", str(tmp_path))
    assert created.returncode == 0, created.stdout + created.stderr
    return tmp_path / "demo-sys"


@pytest.fixture
def system_with_members(kickstart_run, system_root: Path) -> Path:
    for args in (
        ("service", "demo-api", "--lang", "python", "--root", str(system_root / "services")),
        ("frontend", "demo-web", "--root", str(system_root / "apps")),
    ):
        created = _create(kickstart_run, *args)
        assert created.returncode == 0, created.stdout + created.stderr
        assert "as a member of system 'demo-sys'" in " ".join(created.stdout.split())
    return system_root


def _discovery_script(root: Path) -> str:
    workflow = yaml.safe_load((root / GITHUB_DIR / "workflows/test.yml").read_text())
    steps = workflow["jobs"]["discover-children"]["steps"]
    return next(step["run"] for step in steps if step.get("id") == "children")


def _run_discovery(root: Path, tmp_path: Path, **env: str) -> tuple[subprocess.CompletedProcess[str], Path]:
    """Run the workflow's discovery step against a generated system with GitHub's default `bash -e`."""
    if shutil.which("jq") is None:
        pytest.skip("jq is required to exercise the CI discovery step")
    output = tmp_path / "github-output"
    output.write_text("")
    completed = subprocess.run(
        ["bash", "-e", "-c", _discovery_script(root)],
        cwd=root,
        env={**os.environ, "GITHUB_OUTPUT": str(output), **env},
        capture_output=True,
        text=True,
    )
    return completed, output


def _discover(root: Path, tmp_path: Path) -> list[dict[str, str]]:
    completed, output = _run_discovery(root, tmp_path)
    assert completed.returncode == 0, completed.stderr
    key, _, value = output.read_text().strip().partition("=")
    assert key == "children"
    return json.loads(value)


def test_members_record_their_system_and_get_no_repository_root_files(system_with_members: Path) -> None:
    for member in ("services/demo-api", "apps/demo-web"):
        child = system_with_members / member
        manifest = json.loads((child / ".kickstart/scaffold.json").read_text())
        assert manifest["project"]["repo_layout"] == "system-member"
        assert not (child / GITHUB_DIR).exists()
        assert not any(path.startswith(GITHUB_DIR) for path in manifest["ownership"])
        operations = (child / "docs/operations/README.md").read_text()
        assert "enclosing system root's `.github/workflows/test.yml` runs this project's `make check`" in operations

    root_manifest = json.loads((system_with_members / ".kickstart/scaffold.json").read_text())
    assert "run that target in each contained project" in root_manifest["composition"]["validation"]


def test_root_lifecycle_targets_run_each_member(system_with_members: Path) -> None:
    assert _make(system_with_members, "children").stdout.split() == ["apps/demo-web", "services/demo-api"]

    # Dry runs still recurse: the child commands appear without installing anything.
    install = _make(system_with_members, "-n", "install")
    assert install.returncode == 0, install.stderr
    assert "bun install" in install.stdout and "poetry install" in install.stdout
    for target in ("test", "check"):
        dry_run = _make(system_with_members, "-n", target)
        assert dry_run.returncode == 0, dry_run.stderr
        assert "test -f docs/knowledge/README.md" in dry_run.stdout
        assert "bun run test" in dry_run.stdout and "python -m pytest" in dry_run.stdout
    check = _make(system_with_members, "-n", "check").stdout
    assert check.index("Checking system docs") < check.index("Checking contained projects")
    assert "ruff check ." in check and "bun run lint" in check
    build = _make(system_with_members, "-n", "build")
    assert "bun run build" in build.stdout and "poetry build" in build.stdout

    root_only = _make(system_with_members, "check", "CHILDREN=")
    assert root_only.returncode == 0, root_only.stderr
    assert "Checking contained projects: none" in root_only.stdout
    one = _make(system_with_members, "-n", "check", "CHILDREN=apps/demo-web")
    assert "bun run lint" in one.stdout and "ruff check" not in one.stdout


def test_root_build_skips_members_without_build_and_check_fails_without_check(kickstart_run, system_root: Path) -> None:
    created = _create(kickstart_run, "lib", "core", "--lang", "python", "--root", str(system_root / "libs"))
    assert created.returncode == 0, created.stdout + created.stderr
    build = _make(system_root, "build")
    assert build.returncode == 0, build.stderr
    assert "libs/core declares no build; skipping." in build.stdout

    broken = system_root / "tools/broken"
    shutil.copytree(system_root / "libs/core/.kickstart", broken / ".kickstart")
    (broken / "Makefile").write_text("install:\n\t@true\n")
    assert _make(system_root, "children").stdout.split() == ["libs/core", "tools/broken"]
    check = _make(system_root, "check", "CHILDREN=tools/broken")
    assert check.returncode != 0
    assert "No rule to make target" in check.stderr and "check" in check.stderr


def test_root_ci_checks_each_discovered_member(system_with_members: Path, tmp_path: Path) -> None:
    workflow = yaml.safe_load((system_with_members / GITHUB_DIR / "workflows/test.yml").read_text())
    jobs = workflow["jobs"]
    assert list(jobs) == ["generated-contracts", "discover-children", "child-check"]
    child_check = jobs["child-check"]
    assert child_check["needs"] == "discover-children"
    assert child_check["if"] == "needs.discover-children.outputs.children != '[]'"
    assert child_check["strategy"]["matrix"]["include"] == "${{ fromJSON(needs.discover-children.outputs.children) }}"
    conditions = {step.get("if") for step in child_check["steps"]}
    assert {f"matrix.language == '{language}'" for language in MEMBER_SETUP_LANGUAGES} <= conditions
    last = child_check["steps"][-1]
    assert last["run"] == 'make -C "$CHILD" check' and last["env"] == {"CHILD": "${{ matrix.path }}"}

    build = yaml.safe_load((system_with_members / GITHUB_DIR / "workflows/build.yml").read_text())
    assert all("CHILDREN=" in step["run"] for step in build["jobs"]["workspace"]["steps"] if "run" in step)

    assert _discover(system_with_members, tmp_path) == [
        {"path": "apps/demo-web", "language": "typescript"},
        {"path": "services/demo-api", "language": "python"},
    ]


def test_empty_system_discovers_no_members(system_root: Path, tmp_path: Path) -> None:
    assert _discover(system_root, tmp_path) == []
    check = _make(system_root, "check")
    assert check.returncode == 0, check.stderr
    assert "Checking contained projects: none" in check.stdout


def test_nested_system_and_projects_outside_slots_stay_standalone(
    kickstart_run, system_root: Path, tmp_path: Path
) -> None:
    nested = _create(kickstart_run, "system", "inner", "--runtime", "local", "--root", str(system_root / "services"))
    assert nested.returncode == 0, nested.stdout + nested.stderr
    assert "Systems are not wired into another system" in " ".join(nested.stdout.split())
    inner = system_root / "services/inner"
    assert json.loads((inner / ".kickstart/scaffold.json").read_text())["project"]["repo_layout"] == "monorepo"
    assert (inner / GITHUB_DIR / "workflows/test.yml").is_file()

    stray = _create(kickstart_run, "lib", "stray", "--lang", "python", "--root", str(system_root / "packages"))
    assert stray.returncode == 0, stray.stdout + stray.stderr
    assert "not in one of its component slots" in " ".join(stray.stdout.split())
    stray_root = system_root / "packages/stray"
    assert (
        json.loads((stray_root / ".kickstart/scaffold.json").read_text())["project"]["repo_layout"] == "single-project"
    )
    assert (stray_root / GITHUB_DIR / "workflows/ci.yml").is_file()

    member = _create(kickstart_run, "cli", "ops", "--lang", "python", "--root", str(inner / "tools"))
    assert "as a member of system 'inner'" in " ".join(member.stdout.split())

    assert _make(system_root, "children").stdout.split() == []
    assert _make(inner, "children").stdout.split() == ["tools/ops"]
    assert _discover(system_root, tmp_path) == []


def test_gh_is_refused_for_a_member(kickstart_run, system_root: Path) -> None:
    refused = _create(kickstart_run, "service", "api", "--gh", "--root", str(system_root / "services"))
    assert refused.returncode == 1
    assert "--gh does not apply to a project created inside system 'demo-sys'" in " ".join(refused.stdout.split())
    assert not (system_root / "services/api").exists()


def test_adoption_accepts_members_through_the_system_root(kickstart_run, system_with_members: Path) -> None:
    member = system_with_members / "services/demo-api"
    adopted = kickstart_run("adopt", str(member), "--check", "--json", capture_output=True, text=True)
    assert adopted.returncode == 0, adopted.stdout

    shutil.rmtree(system_with_members / GITHUB_DIR / "workflows")
    gap = kickstart_run("adopt", str(member), "--check", "--json", capture_output=True, text=True)
    assert gap.returncode == 1
    workflow = next(item for item in json.loads(gap.stdout)["artifacts"] if item["path"] == ".github/workflows/")
    assert workflow["present"] is False and "system root 'demo-sys'" in workflow["issue"]


def test_a_system_generated_before_member_wiring_keeps_children_standalone(kickstart_run, system_root: Path) -> None:
    manifest_path = system_root / ".kickstart/scaffold.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["composition"]["validation"] = LEGACY_SYSTEM_VALIDATION
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")

    created = _create(kickstart_run, "service", "api", "--lang", "python", "--root", str(system_root / "services"))

    assert created.returncode == 0, created.stdout + created.stderr
    assert "validates scaffold files only" in " ".join(created.stdout.split())
    child = system_root / "services/api"
    assert json.loads((child / ".kickstart/scaffold.json").read_text())["project"]["repo_layout"] == "single-project"
    assert (child / GITHUB_DIR / "workflows/ci.yml").is_file()


def test_ci_discovery_fails_instead_of_dropping_an_unreadable_member(system_with_members: Path, tmp_path: Path) -> None:
    # A listed project without a manifest, ahead of a valid one, must fail the step, not shrink the matrix.
    completed, output = _run_discovery(system_with_members, tmp_path, CHILDREN="services/ghost apps/demo-web")

    assert completed.returncode != 0
    assert output.read_text() == ""
