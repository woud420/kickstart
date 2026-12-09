"""Human and JSON consumers share bounded drift findings and exit codes."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from src.cli.main import app
from src.generator.service import ServiceGenerator


@pytest.fixture
def project(tmp_path: Path) -> Path:
    ServiceGenerator("api", "python", False, {}, root=str(tmp_path)).create()
    return tmp_path / "api"


def test_human_output_names_classes_and_finding(project: Path) -> None:
    (project / ".github/workflows/ci.yml").write_text("jobs: {custom: {}}\n")
    result = CliRunner().invoke(app, ["drift", str(project)])
    assert result.exit_code == 1, result.output
    assert "stale" in result.output and "ci:" in result.output
    assert "standard job 'check'" in result.output


def test_adopt_and_drift_report_the_same_ci_finding(project: Path) -> None:
    (project / ".github/workflows/ci.yml").write_text("jobs: {custom: {}}\n")
    runner = CliRunner()
    standalone = runner.invoke(app, ["drift", str(project), "--json"])
    adopted = runner.invoke(app, ["adopt", str(project), "--check", "--json"])
    assert standalone.exit_code == adopted.exit_code == 1
    assert json.loads(adopted.output)["drift"] == json.loads(standalone.output)
    human = runner.invoke(app, ["adopt", str(project), "--check"])
    assert human.exit_code == 1 and "standard job 'check'" in human.output


def test_unrecorded_coverage_and_usage_errors_are_distinct(project: Path, tmp_path: Path) -> None:
    path = project / ".kickstart/scaffold.json"
    manifest = json.loads(path.read_text())
    del manifest["ownership"]
    path.write_text(json.dumps(manifest))
    runner = CliRunner()
    result = runner.invoke(app, ["drift", str(project), "--json"])
    assert result.exit_code == 1
    assert not json.loads(result.output)["recorded"]
    assert runner.invoke(app, ["drift", str(tmp_path / "missing")]).exit_code == 2
    assert runner.invoke(app, ["drift", str(tmp_path)]).exit_code == 2


def test_json_with_brackets_and_long_paths_is_valid(tmp_path: Path) -> None:
    root = tmp_path / ("[literal]-" + "long" * 25)
    root.mkdir()
    ServiceGenerator("api", "python", False, {}, root=str(root)).create()
    result = CliRunner().invoke(app, ["drift", str(root / "api"), "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["root"] == str(root / "api")


def test_human_output_prints_managed_diff_without_user_prose(project: Path) -> None:
    agents = project / "AGENTS.md"
    agents.write_text(
        agents.read_text().replace("orientation surface", "edited managed surface") + "\nPrivate outside-fence note\n"
    )
    result = CliRunner().invoke(app, ["drift", str(project)])
    assert result.exit_code == 1, result.output
    assert "edited managed surface" in result.output and "--- expected/AGENTS.md" in result.output
    assert "Private outside-fence note" not in result.output


def _record_jwt(project: Path, *, ownership: bool = True) -> None:
    path = project / ".kickstart/scaffold.json"
    manifest = json.loads(path.read_text())
    manifest["extensions"]["auth"] = "jwt"
    if not ownership:
        del manifest["ownership"]
    path.write_text(json.dumps(manifest))


def test_fresh_scaffold_reports_supported_facts_and_exits_zero(project: Path) -> None:
    result = CliRunner().invoke(app, ["drift", str(project), "--json"])
    assert result.exit_code == 0, result.output
    facts = json.loads(result.output)["facts"]
    assert [(fact["fact"], fact["value"], fact["status"]) for fact in facts] == [
        ("artifacts.image", "dockerfile", "supported"),
        ("execution.platforms", "local", "unchecked"),
    ]


@pytest.mark.parametrize("ownership", [True, False])
def test_unsupported_fact_is_listed_in_json_and_fails_both_commands(project: Path, ownership: bool) -> None:
    _record_jwt(project, ownership=ownership)
    runner = CliRunner()

    standalone = runner.invoke(app, ["drift", str(project), "--json"])
    adopted = runner.invoke(app, ["adopt", str(project), "--check", "--json"])

    assert standalone.exit_code == adopted.exit_code == 1
    payload = json.loads(standalone.output)
    assert json.loads(adopted.output)["drift"] == payload
    assert not json.loads(adopted.output)["complete"]
    finding = next(fact for fact in payload["facts"] if fact["fact"] == "extensions.auth")
    assert set(finding) == {"fact", "value", "expected", "status", "detail"}
    assert (finding["value"], finding["status"]) == ("jwt", "unsupported")
    assert {"kind": "dependency", "target": "python-jose"} in finding["expected"]
    assert {"kind": "path", "target": "src/handler/auth.py"} in finding["expected"]


def test_human_output_lists_recorded_facts_with_expected_evidence(project: Path) -> None:
    _record_jwt(project)
    runner = CliRunner()
    for args in (["drift", str(project)], ["adopt", str(project), "--check"]):
        result = runner.invoke(app, args)
        assert result.exit_code == 1, result.output
        assert "Recorded facts:" in result.output
        assert "unsupported extensions.auth: jwt" in result.output
        assert "dependency python-jose" in result.output
        assert "supported artifacts.image: dockerfile" in result.output


def test_manifest_without_checkable_facts_says_so(project: Path) -> None:
    path = project / ".kickstart/scaffold.json"
    manifest = json.loads(path.read_text())
    manifest["artifacts"] = {}
    manifest["execution"]["platforms"] = []
    path.write_text(json.dumps(manifest))

    result = CliRunner().invoke(app, ["drift", str(project)])

    assert result.exit_code == 0, result.output
    assert "Recorded facts: none" in result.output


def test_human_output_names_unavailable_ownership(project: Path) -> None:
    path = project / ".kickstart/scaffold.json"
    manifest = json.loads(path.read_text())
    del manifest["ownership"]
    path.write_text(json.dumps(manifest))
    result = CliRunner().invoke(app, ["drift", str(project)])
    assert result.exit_code == 1
    assert "Ownership is unrecorded; drift coverage is unavailable" in result.output
