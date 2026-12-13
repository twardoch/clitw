# this_file: tests/test_cli3.py
"""Offline Typer dispatch, profile state and provider execution."""

import json
import os
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clitwy import run
from clitwy.cli import app
from clitwy.core.models import RunResult


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_BIN_HOME", str(tmp_path / "bin"))
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "legacy"))
    monkeypatch.delenv("CLITWY_HOME", raising=False)


def invoke(*args: str, code: int = 0, input: str | None = None):
    r = CliRunner().invoke(app, list(args), input=input)
    assert r.exit_code == code, (r.output, r.exception)
    return r.stdout


def test_global_home_and_profile(tmp_path):
    root = ("--home", str(tmp_path), "--json")
    provider = "mcp:octen"
    invoke(*root, "profile", "add", provider, "work")
    invoke(*root, "--profile", "work", "env", "set", "TEST", "value", "--provider", provider)
    assert "value" not in invoke(*root, "profile", "show", provider, "work")
    assert (tmp_path / "profiles.json").exists()
    assert "CLITWY_HOME" not in os.environ


def test_env_set_prompts_only_for_missing_values():
    from clitwy.secrets.profiles import get_env

    args = ["env", "set", "TEST"]
    result = CliRunner().invoke(app, args, input="private-value\n")
    assert result.exit_code == 0 and "private-value" not in result.output
    assert get_env()["TEST"] == "private-value"
    invoke(*args, "")
    assert get_env()["TEST"] == ""


def test_capture_and_argv(tmp_path):
    wrapper = tmp_path / "legacy/bin" / ("mcx-fixture.py" if os.name == "nt" else "mcx-fixture")
    wrapper.parent.mkdir(parents=True)
    wrapper.write_text(
        f"#!{sys.executable}\nimport json,sys\nprint(json.dumps(sys.argv[1:]))\nprint(123,file=sys.stderr)\nsys.exit(24)\n"
    )
    wrapper.chmod(0o755)
    argv = ["--", "--help", "--json", "two words", "", "-1"]
    result = run("fixture", argv, capture=True)
    assert (
        isinstance(result, RunResult)
        and result.exit_code == 24
        and result.data == argv
        and result.stderr.strip() == "123"
    )


def test_secret_and_env_commands(tmp_path, monkeypatch):
    from clitwy.secrets.store import FileStore
    from clitwy.services import profile_service

    monkeypatch.setattr(profile_service, "KeyringStore", FileStore)
    ref = "clitwy/mcp:octen/default/TEST"
    assert "private-value" not in invoke("secret", "set", ref, input="private-value\n")
    assert ref in invoke("secret", "ls")
    assert "private-value" not in invoke("secret", "get", ref)
    assert "private-value" in invoke("secret", "get", ref, "--reveal")
    invoke("secret", "rm", ref)
    assert ref not in invoke("secret", "ls")
    source = tmp_path / "source"
    source.write_text("TEST=private-value\n")
    target = tmp_path / "target"
    assert "private-value" not in invoke("env", "import", str(source))
    assert "private-value" not in invoke("env", "export", str(target))
    assert "private-value" in target.read_text()
    invoke("env", "unset", "TEST")
    assert "TEST" not in invoke("env", "show")


def test_profile_selection_and_auth(tmp_path, monkeypatch):
    from clitwy.backends import get_backend
    from clitwy.core.models import Job

    provider = "mcp:octen"
    invoke("profile", "copy", provider, "default", "test")
    invoke("profile", "use", provider, "test")
    assert json.loads(invoke("profile", "ls", provider))["default"] == "test"
    backend = get_backend("mcp")
    for action in ("login", "logout", "refresh"):

        def job(record, profile, opts, action=action):
            assert profile.name == "test"
            return Job(kind=action, state="succeeded", provider_id=record.id)

        monkeypatch.setattr(backend, f"auth_{action}", job)
        assert json.loads(invoke("--json", "auth", action, provider))["kind"] == action
    assert "state" in json.loads(invoke("auth", "status", provider, "--profile", "test"))
    invoke("profile", "rm", provider, "test")
    assert "test" not in invoke("profile", "ls", provider)


def test_discovery_and_completion():
    from typer.completion import get_completion_script

    for shell in ("bash", "zsh", "fish", "powershell"):
        assert "clitwy" in get_completion_script(prog_name="clitwy", complete_var="_CLITWY_COMPLETE", shell=shell)
    assert "opencli:hackernews" in json.loads(invoke("catalog", "--all", "--json"))
    for args in (["info", "opencli:hackernews"], ["search", "hackernews"]):
        assert json.loads(invoke("--json", *args))["opencli-hackernews"]["id"] == "opencli:hackernews"


def test_doctor_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    result = json.loads(invoke("doctor", "--json"))
    assert {"node", "uv", "chrome", "opencli", "agents", "backends"} <= result.keys()
    assert "error" in result["opencli"]


def test_vendor_jobs_and_mixed_health(tmp_path, monkeypatch):
    from clitwy.backends import get_backend, resolve
    from clitwy.core.models import AuthState, InstallState, Job
    from clitwy.services import health_service

    monkeypatch.setattr("clitwy.builders.sync_shims", lambda provider, action: None)
    providers = [resolve(name) for name in ("opencli:hackernews", "navidm:bluesky", "cla:gimp")]
    monkeypatch.setattr(health_service, "installed", lambda: providers)
    for provider in providers:
        backend = get_backend(provider.backend)
        monkeypatch.setattr(
            backend, "status", lambda p, prof: InstallState(installed=True, auth=AuthState(state="none"))
        )
        for action in ("install", "upgrade", "uninstall"):
            monkeypatch.setattr(
                backend, action, lambda p, opts, action=action: Job(kind=action, provider_id=p.id, state="succeeded")
            )
            assert json.loads(invoke("--json", action, provider.id))["provider_id"] == provider.id
    rows = json.loads(invoke("status", "--json"))
    assert {row["id"] for row in rows} == {p.id for p in providers}
    assert all({"installed", "auth", "health", "update_available"} <= row.keys() for row in rows)
    checks = json.loads(invoke("check", "--json", *(p.id for p in providers), code=2))
    assert {row["id"] for row in checks} == {p.id for p in providers}


@pytest.mark.parametrize("name", ["mcp:octen", "mcx-archive-wayback-api"])
def test_real_offline_install(name):
    job = json.loads(invoke("--json", "install", name))
    assert job["state"] == "succeeded"
    assert json.loads(invoke("status", job["provider_id"], "--json"))[0]["installed"]
    invoke("uninstall", job["provider_id"])
    assert not json.loads(invoke("status", job["provider_id"], "--json"))[0]["installed"]


def test_run_separates_wrapper_flags_and_provider_argv(monkeypatch):
    def record(name, args, **options):
        assert name == "opencli:hackernews"
        assert options == {"allow_write": True, "profile": "work"}
        assert args == ["--", "--profile", "other", "--help", "--json", "", "-2"]
        return 23

    monkeypatch.setattr("clitwy.cli.run", record)
    invoke(
        "--profile",
        "work",
        "run",
        "--allow-write",
        "opencli:hackernews",
        "--",
        "--profile",
        "other",
        "--help",
        "--json",
        "",
        "-2",
        code=23,
    )


def test_capture_rejects_foreign_launcher_and_masks_legacy_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("OCTEN_API_KEY", "synthetic-fixture-key")
    wrapper = tmp_path / "legacy/bin" / ("mcx-octen-mcpk.py" if os.name == "nt" else "mcx-octen-mcpk")
    wrapper.parent.mkdir(parents=True)
    wrapper.write_text(
        f"#!{sys.executable}\nimport json,os,sys\nvalue=os.environ['OCTEN_API_KEY']\nprint(json.dumps([value]))\nprint(value,file=sys.stderr)\n"
    )
    wrapper.chmod(0o755)
    for name in ("mcp:octen", "octen", "mcx-octen-mcpk"):
        result = run(name, capture=True)
        assert result.exit_code == 66
        assert "synthetic-fixture-key" not in result.model_dump_json()
    wrapper.rename(wrapper.with_name("mcx-legacy-fixture" + wrapper.suffix))
    result = run("legacy-fixture", capture=True)
    assert result.exit_code == 0 and result.data == ["[REDACTED]"]
    assert "synthetic-fixture-key" not in result.model_dump_json()


@pytest.mark.parametrize("name", ["octen", "mcx-archive-wayback-api"])
def test_explicit_reinstall_after_removal(name):
    for action in ("install", "upgrade", "uninstall"):
        assert json.loads(invoke("--json", action, name))["state"] == "succeeded"
    assert run(name, capture=True).exit_code == 127
    assert json.loads(invoke("--json", "install", name, code=1))["state"] == "failed"
    assert json.loads(invoke("--json", "install", name, "--restore"))["state"] == "succeeded"


def test_reject_profile_on_legacy_auth_routes(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("A selection must not silently use the default profile")

    monkeypatch.setattr("clitwy.mcp.login.cli_login", unexpected)
    monkeypatch.setattr("clitwy.credentials.cli_keys", unexpected)
    for args in (["auth", "--list", "octen"], ["auth", "keys", "octen"], ["mcp", "login", "octen"]):
        invoke("--profile", "fake", *args, code=2)
