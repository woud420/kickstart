from typer.testing import CliRunner

import src.cli.create as cli_create
from src.cli.main import app


def test_interactive_create_service(tmp_path, monkeypatch):
    runner = CliRunner()
    recorded = {}

    def fake_create_service(name, lang, gh, config, helm=False, root=None):
        recorded["name"] = name
        recorded["root"] = root
        recorded["lang"] = lang

    monkeypatch.setattr(cli_create, "create_service", fake_create_service)
    monkeypatch.setattr(cli_create, "load_config", lambda: {})

    inputs = f"service\nmy-svc\n{tmp_path}\npython\nn\nn\nnone\nnone\nnone\nfastapi\n"
    result = runner.invoke(app, ["create"], input=inputs)
    assert result.exit_code == 0
    assert recorded["name"] == "my-svc"
    assert recorded["root"] == str(tmp_path)
