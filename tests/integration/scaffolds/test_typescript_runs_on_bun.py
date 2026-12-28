"""Generated TypeScript projects run every tool on Bun; only `wrangler dev` needs Node.js."""

import json
from pathlib import Path

import pytest

from tests.integration.conftest import KickstartRunner

NODE_LAUNCHERS = {"node", "npm", "npx", "prettier", "tsc", "tsx", "vite", "vitest", "wrangler"}


@pytest.mark.parametrize(
    ("args", "node_scripts"),
    [
        (("service", "--lang", "typescript"), set()),
        (("cli", "--lang", "typescript"), set()),
        (("frontend",), set()),
        (("service", "--lang", "typescript", "--runtime", "cloudflare-workers"), {"dev"}),
        (("service", "--lang", "rust", "--runtime", "cloudflare-workers"), {"dev"}),
    ],
)
def test_generated_scripts_run_on_bun(
    args: tuple[str, ...],
    node_scripts: set[str],
    kickstart_run: KickstartRunner,
    repo_root: Path,
    tmp_path: Path,
) -> None:
    kind, *options = args
    completed = kickstart_run(
        "create", kind, "app", *options, "--root", str(tmp_path), cwd=repo_root, capture_output=True, text=True
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr

    project = tmp_path / "app"
    scripts: dict[str, str] = json.loads((project / "package.json").read_text())["scripts"]
    on_node = {
        name
        for name, script in scripts.items()
        if any(command.split()[0] in NODE_LAUNCHERS for command in script.split("&&"))
    }
    assert on_node == node_scripts
    assert "setup-node" not in (project / ".github/workflows/ci.yml").read_text()
    for entrypoint in project.glob("bin/*.js"):
        assert entrypoint.read_text().startswith("#!/usr/bin/env bun\n")
