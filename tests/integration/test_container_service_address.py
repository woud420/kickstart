"""A container service answers through a published port, so it never listens on loopback only."""

from pathlib import Path

import pytest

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
