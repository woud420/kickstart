"""A container service answers through a published port, so it never listens on loopback only."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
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
    user = re.search(r"^USER ([1-9][0-9]*):([1-9][0-9]*)$", (project / "Dockerfile").read_text(), re.MULTILINE)
    assert user, "kubelet must be able to verify the image user numerically"
    cluster = os.environ.get("KICKSTART_TEST_KIND_CLUSTER")
    if not shutil.which("helm") and not cluster:
        pytest.skip("requires helm to render the generated deployment")
    rendered = subprocess.check_output(
        ["helm", "template", "audit", "helm/api", "--show-only", "templates/deployment.yaml"], cwd=project
    )
    pod_spec = yaml.safe_load(rendered)["spec"]["template"]["spec"]
    assert pod_spec["securityContext"]["runAsNonRoot"] is True
    container = pod_spec["containers"][0]
    liveness = container["livenessProbe"]["httpGet"]
    readiness = container["readinessProbe"]["httpGet"]
    assert liveness == {"path": live, "port": "http"}
    assert readiness == {"path": ready, "port": "http"}

    if cluster:
        check_cluster_routes(project, cluster, (live, ready), user.groups())


def check_cluster_routes(project: Path, cluster: str, paths: tuple[str, str], user: tuple[str, ...]) -> None:
    namespace = f"kickstart-helm-{uuid4().hex[:12]}"
    context = f"kind-{cluster}"
    kube = ["kubectl", "--context", context, "--namespace", namespace]
    tag = f"{namespace}:test"
    with ExitStack() as cleanup:
        subprocess.run(["docker", "build", "--quiet", "--tag", tag, "."], cwd=project, check=True)
        cleanup.callback(subprocess.run, ["docker", "image", "rm", tag], check=True)
        subprocess.run(["kind", "load", "docker-image", tag, "--name", cluster], check=True)
        subprocess.run([*kube, "create", "namespace", namespace], check=True)
        cleanup.callback(subprocess.run, [*kube, "delete", "namespace", namespace, "--wait=false"], check=True)
        subprocess.run(
            [
                "helm",
                "install",
                "api",
                "helm/api",
                "--kube-context",
                context,
                "--namespace",
                namespace,
                "--set-string",
                f"image.repository={namespace}",
                "--set-string",
                "image.tag=test",
                "--wait",
                "--timeout",
                "3m",
            ],
            cwd=project,
            check=True,
        )
        subprocess.run([*kube, "rollout", "status", "deployment/api", "--timeout=90s"], check=True)
        subprocess.run([*kube, "wait", "--for=condition=Ready", "pods", "--all", "--timeout=90s"], check=True)
        pods = json.loads(subprocess.check_output([*kube, "get", "pods", "-o", "json"]))["items"]
        assert len(pods) == 2
        for pod in pods:
            name = pod["metadata"]["name"]
            uid = subprocess.check_output([*kube, "exec", name, "--", "id", "-u"], text=True).strip()
            gid = subprocess.check_output([*kube, "exec", name, "--", "id", "-g"], text=True).strip()
            assert (uid, gid) == user
            print(f"{name} Ready, UID {uid}, GID {gid}")

        proxy = f"/api/v1/namespaces/{namespace}/services/http:api:http/proxy"
        for path in paths:
            subprocess.run([*kube, "get", "--raw", proxy + path], check=True)
        missing = subprocess.run([*kube, "get", "--raw", proxy + "/no-such-route"], capture_output=True, text=True)
        assert missing.returncode != 0 and "NotFound" in missing.stderr, missing.stderr


def test_cpp_helm_refused_before_generation(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="remove --helm"):
        ServiceGenerator("api", "c++", False, {}, helm=True, root=str(tmp_path)).create()
    assert not (tmp_path / "api").exists()
    ServiceGenerator("api", "c++", False, {}, root=str(tmp_path)).create()
    assert (tmp_path / "api/src/main.cpp").is_file()
