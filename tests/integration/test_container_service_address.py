"""A container service answers through a published port, so it never listens on loopback only."""

import os
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

import pytest
import yaml

from src.generator.service import ServiceGenerator

LISTENERS = {
    "python": ("src/config/settings.py", 'host: str = "0.0.0.0"'),
    "rust": ("src/main.rs", '.bind("0.0.0.0:8080")'),
    "typescript": ("src/config/env.ts", 'HOST: z.string().default("0.0.0.0")'),
}


@pytest.mark.parametrize("language", sorted(LISTENERS))
def test_generated_container_service_listens_on_every_interface(tmp_path: Path, language: str) -> None:
    ServiceGenerator("api", language, False, {}, root=str(tmp_path)).create()
    project = tmp_path / "api"
    source, listener = LISTENERS[language]

    assert listener in (project / source).read_text()
    assert "EXPOSE 8080\n" in (project / "Dockerfile").read_text()


@pytest.mark.parametrize(
    "language,framework,live,ready",
    [
        ("python", None, "/healthz", "/healthz"),
        ("python", "minimal", "/health", "/health"),
        ("go", None, "/healthz", "/healthz"),
        ("rust", None, "/healthz", "/healthz"),
        ("typescript", None, "/healthz", "/readyz"),
    ],
)
def test_service_chart_probes(tmp_path: Path, language: str, framework: str | None, live: str, ready: str) -> None:
    ServiceGenerator("api", language, False, {}, helm=True, root=str(tmp_path), framework=framework).create()
    project = tmp_path / "api"
    if not shutil.which("helm") and os.environ.get("KICKSTART_TEST_HELM_IMAGES") != "1":
        pytest.skip("requires helm to render the generated deployment")
    rendered = subprocess.check_output(
        ["helm", "template", "audit", "helm/api", "--show-only", "templates/deployment.yaml"], cwd=project
    )
    container = yaml.safe_load(rendered)["spec"]["template"]["spec"]["containers"][0]
    liveness = container["livenessProbe"]["httpGet"]
    readiness = container["readinessProbe"]["httpGet"]
    assert liveness == {"path": live, "port": "http"}
    assert readiness == {"path": ready, "port": "http"}

    if os.environ.get("KICKSTART_TEST_HELM_IMAGES") == "1":
        port = next(p["containerPort"] for p in container["ports"] if p["name"] == liveness["port"])
        check_image_routes(project, port, (liveness["path"], readiness["path"]))


def check_image_routes(project: Path, port: int, paths: tuple[str, str]) -> None:
    tag = f"kickstart-helm-test:{uuid4().hex}"
    subprocess.run(["docker", "build", "--quiet", "--tag", tag, "."], cwd=project, check=True)
    try:
        container = subprocess.check_output(
            ["docker", "run", "--detach", "--publish", f"127.0.0.1::{port}", tag], text=True
        ).strip()
        try:
            address = subprocess.check_output(["docker", "port", container, f"{port}/tcp"], text=True).strip()
            for path, status in [(paths[0], "200"), (paths[1], "200"), ("/no-such-route", "404")]:
                result = subprocess.check_output(
                    [
                        "curl",
                        "--silent",
                        "--show-error",
                        "--retry",
                        "5",
                        "--retry-connrefused",
                        "--retry-all-errors",
                        "--max-time",
                        "3",
                        "--output",
                        os.devnull,
                        "--write-out",
                        "%{http_code}",
                        f"http://{address}{path}",
                    ],
                    text=True,
                )
                assert result == status, f"GET {path} returned {result}"
        finally:
            subprocess.run(["docker", "rm", "--force", container], check=True)
    finally:
        subprocess.run(["docker", "image", "rm", tag], check=True)


def test_cpp_helm_refused_before_generation(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="remove --helm"):
        ServiceGenerator("api", "c++", False, {}, helm=True, root=str(tmp_path)).create()
    assert not (tmp_path / "api").exists()
    ServiceGenerator("api", "c++", False, {}, root=str(tmp_path)).create()
    assert (tmp_path / "api/src/main.cpp").is_file()
