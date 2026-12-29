"""Exercise the generated release step with a generated service and local HTTP responses."""

import json
import os
import runpy
import socket
import subprocess
import sys
from http.client import HTTPResponse
from pathlib import Path

import pytest
import yaml

ORIGIN = "https://local.example.test"
RELEASE = "build-7-attempt-2"


@pytest.fixture
def service(kickstart_run, tmp_path: Path) -> Path:
    kickstart_run(
        "create",
        "service",
        "sample",
        "--lang",
        "python",
        "--framework",
        "minimal",
        "--route-policy-origin",
        ORIGIN,
        cwd=tmp_path,
        check=True,
    )
    return tmp_path / "sample"


def _status(handler, path: str) -> int:
    # A full HTTP exchange with the generated handler, without opening a listening port.
    client, server = socket.socketpair()
    with client, server:
        client.settimeout(3)
        client.sendall(f"GET {path} HTTP/1.0\r\n\r\n".encode())
        handler(server, ("127.0.0.1", 0), object())
        with HTTPResponse(client) as response:
            response.begin()
            return response.status


def _run_action(service: Path, report: Path, release: str = RELEASE) -> subprocess.CompletedProcess[str]:
    directory = service / "scripts/route-policy"
    action = yaml.safe_load((directory / "action.yml").read_text())
    assert action["runs"]["using"] == "composite"
    assert {key for key, value in action["inputs"].items() if value["required"]} == {"report", "deployment-id"}
    (step,) = action["runs"]["steps"]
    inputs = {"${{ inputs.report }}": str(report), "${{ inputs.deployment-id }}": release}
    env = {key: inputs[value] for key, value in step["env"].items()}
    return subprocess.run(
        [step["shell"], "-e", "-c", step["run"]],
        cwd=service.parent,
        text=True,
        capture_output=True,
        env={"PATH": os.environ["PATH"], "GITHUB_ACTION_PATH": str(directory), **env},
    )


def test_service_observations_follow_the_release_not_the_report(service: Path):
    handler = runpy.run_path(str(service / "src/main.py"))["SampleHandler"]
    observations = {f"GET {path}": {"anonymous": _status(handler, path)} for path in ("/", "/health")}
    assert _status(handler, "/missing") == 404
    results = {"version": 1, "base_url": ORIGIN, "routes": observations}
    report = service.parent / "result with spaces.json"
    assert _run_action(service, report).returncode != 0
    report.write_text(json.dumps(results))
    assert _run_action(service, report).returncode != 0  # Bare fixture lacks a deployment ID.
    report.write_text(json.dumps({"deployment_id": RELEASE, "results": results}))
    checked = _run_action(service, report)
    assert checked.returncode == 0, checked.stderr
    assert "Deployment report matches" in checked.stdout
    for supplied in ("build-7-attempt-3", "", " "):
        assert _run_action(service, report, supplied).returncode != 0
    for mismatch in [
        {"base_url": "https://other.test"},
        {"routes": {"GET /": observations["GET /"]}},
        {"routes": {**observations, "GET /extra": {"anonymous": 200}}},
        {"routes": {**observations, "GET /health": {"anonymous": 503}}},
        {"routes": {**observations, "GET /health": {"anonymous": 200.0}}},
        {"routes": {**observations, "GET /health": {}}},
    ]:
        report.write_text(json.dumps({"deployment_id": RELEASE, "results": {**results, **mismatch}}))
        assert _run_action(service, report).returncode != 0


def test_ci_rejects_invalid_declarations_and_duplicate_keys(service: Path):
    policy = service / "route-policy.json"
    for routes in [
        "{}",
        '{"GET /": "public", "GET /": "admin"}',
        '{"GET /items/{id}": "public", "GET /items/{name}": "public"}',
        '{"GET /../items": "public"}',
        '{"GET /*": "public"}',
        '{"GET /": ["public", "admin"]}',
        '{"GET /": "unknown"}',
    ]:
        policy.write_text('{"version":1,"base_url":"https://example.test","routes":' + routes + "}")
        result = subprocess.run(["make", "route-policy"], cwd=service, capture_output=True)
        assert result.returncode != 0, routes


def test_custom_tiers_require_exact_observations(service: Path):
    policy = service / "route-policy.json"
    base = {"version": 1, "base_url": ORIGIN}
    routes = {
        "GET /item/{id}": "protected",
        "POST /admin": "admin",
        "PUT /jobs": "service",
        "POST /events": "webhook",
        "GET /local": "local-only",
    }
    cases = {
        "GET /item/{id}": {"anonymous": 401, "invalid_bearer": 401},
        "POST /admin": {"anonymous": 403},
        "PUT /jobs": {"anonymous": 401},
        "POST /events": {"anonymous": 403, "unsigned": 401},
        "GET /local": {"publicly_routed": False},
    }
    policy.write_text(json.dumps({**base, "routes": routes}))
    report = service / "result.json"
    for change, expected in [
        ({}, True),
        ({"GET /item/{id}": {"anonymous": 401}}, False),
        ({"POST /events": {"anonymous": 403, "unsigned": 200}}, False),
        ({"GET /local": {"publicly_routed": 0}}, False),
        ({"POST /admin": {"anonymous": 200}}, False),
        ({"PUT /jobs": {"anonymous": 403, "other": 401}}, False),
    ]:
        results = {**base, "routes": {**cases, **change}}
        report.write_text(json.dumps({"deployment_id": RELEASE, "results": results}))
        assert (_run_action(service, report).returncode == 0) == expected
    # A partial CLI invocation must never silently fall back to declaration-only mode.
    for flag, value in [("--results", str(report)), ("--deployment-id", RELEASE)]:
        code = subprocess.run(
            [sys.executable, "-I", "scripts/route-policy/check.py", str(policy), flag, value],
            cwd=service,
            capture_output=True,
        ).returncode
        assert code != 0
