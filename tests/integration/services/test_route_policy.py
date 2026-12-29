"""Generated route declarations must follow the actual service profile and its CI entry point."""

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from src.api import create_service
from src.cli.main import app
from src.utils.errors import UnsupportedOptionError

ORIGIN = "https://api.example.test:8443"
ASSETS = ("route-policy.json", "docs/contracts/route-policy.md", "scripts/route-policy")
FASTAPI = ("/healthz", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json")


def _reads(*paths: str) -> set[str]:
    return {f"{method} {path}" for path in paths for method in ("GET", "HEAD")}


@pytest.mark.parametrize(
    ("language", "options", "expected"),
    [
        ("python", {}, _reads(*FASTAPI)),
        ("python", {"example": True, "auth": "jwt"}, _reads(*FASTAPI, "/users/{user_id}") | {"POST /users"}),
        ("python", {"framework": "minimal"}, {"GET /", "GET /health"}),
        ("go", {"helm": True}, _reads("/", "/healthz")),
        ("rust", {"auth": "jwt"}, {"GET /", "GET /healthz"}),
        ("typescript", {"auth": "jwt"}, _reads("/healthz", "/readyz")),
        ("ts", {"runtime": "cloudflare-workers"}, {"GET /", "GET /healthz"}),
        ("rust", {"runtime": "cloudflare-workers"}, {"GET /", "GET /healthz"}),
    ],
)
def test_generated_http_inventory(tmp_path: Path, language, options, expected):
    create_service("svc", language, False, {}, root=str(tmp_path), route_policy_origin=ORIGIN, **options)
    project = tmp_path / "svc"
    policy = json.loads((project / "route-policy.json").read_text())
    assert policy == {"version": 1, "base_url": ORIGIN, "routes": dict.fromkeys(expected, "public")}
    assert "make check" in (project / ".github/workflows/ci.yml").read_text()
    check = subprocess.check_output(["make", "-n", "check"], cwd=project, text=True)
    assert "scripts/route-policy/check.py route-policy.json" in check
    subprocess.run(["make", "route-policy"], cwd=project, check=True)
    guide = (project / "docs/contracts/route-policy.md").read_text()
    assert ORIGIN in guide and "make route-policy" in guide and "steps.release.outputs.deployment_id" in guide
    ownership = json.loads((project / ".kickstart/scaffold.json").read_text())["ownership"]
    for path in (*ASSETS[:2], "scripts/route-policy/action.yml", "scripts/route-policy/check.py"):
        assert ownership[path] == "seed"


@pytest.mark.parametrize("language", ["python", "typescript", "go", "cpp", "rust"])
def test_no_policy_by_default(tmp_path: Path, language: str):
    create_service("svc", language, False, {}, root=str(tmp_path))
    project = tmp_path / "svc"
    assert not any((project / path).exists() for path in ASSETS)
    assert "route-policy" not in (project / "Makefile").read_text()


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "http://api.test",
        "https://",
        "https://x/",
        "https://x/path",
        "https://u@x",
        "https://x?",
        "https://x#part",
        "https://a b",
        "https://x:0",
        "https://x:65536",
        "https://x:",
        "https://[1:2]",
    ],
)
def test_invalid_origin_fails_before_writes(tmp_path: Path, origin: str):
    with pytest.raises(UnsupportedOptionError, match="HTTPS origin"):
        create_service("svc", "python", False, {}, root=str(tmp_path), route_policy_origin=origin)
    assert not (tmp_path / "svc").exists()


@pytest.mark.parametrize(
    ("kind", "lang"),
    [("service", "cpp"), ("cli", "python"), ("lib", "rust"), ("frontend", "typescript"), ("system", "python")],
)
def test_cannot_request_policy_without_http_routes(tmp_path: Path, kind: str, lang: str):
    result = CliRunner().invoke(
        app,
        ["create", kind, "demo", "--lang", lang, "--route-policy-origin", ORIGIN, "--root", str(tmp_path)],
    )
    reason = "requires a service with HTTP routes" if kind == "service" else "only applies to services"
    assert result.exit_code != 0
    assert f"--route-policy-origin {reason}" in " ".join(result.stdout.split())
    assert not (tmp_path / "demo").exists()


def test_member_inherits_root_ci_and_keeps_its_local_action(kickstart_run, tmp_path: Path):
    kickstart_run("create", "system", "suite", "--runtime", "local", cwd=tmp_path, check=True)
    root = tmp_path / "suite"
    member = root / "services/svc"
    kickstart_run(
        "create",
        "service",
        "svc",
        "--root",
        "services",
        "--lang",
        "go",
        "--route-policy-origin",
        ORIGIN,
        cwd=root,
        check=True,
    )
    assert not (member / ".github").exists()
    assert (member / "scripts/route-policy/action.yml").is_file()
    assert 'make -C "$CHILD" check' in (root / ".github/workflows/test.yml").read_text()
    assert "route-policy/check.py" in subprocess.check_output(["make", "-n", "check"], cwd=member, text=True)
    kickstart_run("adopt", ".", "--check", cwd=member, check=True)
