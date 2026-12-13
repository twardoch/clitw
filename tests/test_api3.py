# this_file: tests/test_api3.py
"""Use the service API and CLI in the same private state directory."""

import json

import pytest
from typer.testing import CliRunner

from clitwy import api, health
from clitwy.cli import app
from clitwy.core.models import Profile
from clitwy.secrets.profiles import save_profile, use_profile


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "store"))
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.delenv("OCTEN_API_KEY", raising=False)


def test_api_front_door():
    name = "mcp:octen"
    assert api.info(name)["name"] == "mcx-octen-mcpk"
    assert api.search("hackernews", backend="opencli")
    assert api.install(name).state == "succeeded"
    assert api.profiles(name).default == "default"
    assert api.auth_status(name).state == "unconfigured"
    assert api.expose(name, ["codex"], dry_run=True)
    assert api.uninstall(name).state == "succeeded"


def test_check_uses_selected_profile_and_explicit_env(tmp_path, monkeypatch):
    name = "mcp:octen"
    assert api.install(name).state == "succeeded"
    save_profile(Profile(provider_id=name, name="work", env={"OCTEN_API_KEY": "profile-key"}))
    calls = []

    def invoke(command, args, env, deadline, **kwargs):
        calls.append((env["CLITWY_PROFILE"], env["OCTEN_API_KEY"]))
        if args == health.DISCOVERY:
            return ["monitor-list"], None, None
        return {"content": [{"type": "text", "text": "{}"}]}, None, None

    monkeypatch.setattr(health.mcp_probe, "invoke", invoke)
    monkeypatch.setattr(health.health_probes, "invoke", invoke)
    path = tmp_path / "override.env"
    path.write_text("OCTEN_API_KEY=file-key\n")
    result = CliRunner().invoke(app, ["check", name, "--profile", "work", "--env-file", str(path), "--json"])
    assert result.exit_code == 2 and json.loads(result.stdout)[0]["connectivity"] == "reachable"
    assert calls == [("work", "file-key")] * 2
    use_profile(name, "work")
    calls.clear()
    assert api.check("octen")[0]["connectivity"] == "reachable"
    assert calls == [("work", "profile-key")] * 2


def test_first_run_does_not_mix_install_output_into_provider_streams(monkeypatch, capsys):
    from clitwy.backends import get_backend
    from clitwy.core.models import RunResult
    from clitwy.paths import provider_path

    def execute(provider, profile, argv, *, capture):
        assert provider_path(provider.name).is_file()
        return RunResult(exit_code=0, stdout="[]", data=[])

    monkeypatch.setattr(get_backend("mcp"), "run", execute)
    result = api.run("mcp:octen", capture=True)
    assert result.data == [] and result.stdout == "[]"
    assert capsys.readouterr() == ("", "")
