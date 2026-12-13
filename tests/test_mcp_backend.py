# this_file: tests/test_mcp_backend.py
"""Use local processes and loopback HTTP to exercise the protocol and the legacy commands."""

import json
import sys
from pathlib import Path

import pytest
from test_mcp import upstream  # noqa: F401

from clitwy.backends.base import Backend
from clitwy.backends.local import LocalBackend
from clitwy.backends.mcp import MCPBackend
from clitwy.core.catalog import load_catalog
from clitwy.core.errors import NotInstalled, Unconfigured
from clitwy.core.models import Profile, Provider
from clitwy.core.registry import binding_path, records


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLITW_DOTENV", raising=False)


def fixture_provider(backend="local", *, kind="mcp", **install):
    return Provider(
        id=backend + ":resolve",
        name="mcx-resolve-mcp",
        backend=backend,
        kind={kind},
        source={"origin": "fixture", "version": "1", "generated_at": "2026-01-01T00:00:00Z"},
        install={"backend": backend, **install},
    )


def test_local_cli_lifecycle_and_argv():
    backend = LocalBackend()
    assert isinstance(backend, Backend)
    provider = fixture_provider(kind="cli", command=sys.executable, args=["-c", "import sys; print(sys.argv[1])"])
    profile = Profile(provider_id=provider.id)
    assert not backend.status(provider, profile).installed
    with pytest.raises(NotInstalled):
        backend.run(provider, profile, [], capture=True)
    assert backend.install(provider, {}).state == "succeeded"
    assert backend.status(provider, profile).installed
    with pytest.raises(Unconfigured):
        backend.serve_command(provider, profile)
    arg = "quote ' and $(false)"
    assert backend.run(provider, profile, [arg], capture=True).stdout.strip() == arg
    provider.install.args.append("extra")
    assert not backend.status(provider, profile).installed
    assert backend.upgrade(provider, {}).state == "succeeded"
    assert backend.uninstall(provider, {}).state == "succeeded"
    assert Path(sys.executable).exists() and not backend.status(provider, profile).installed
    provider.install.command = "missing-resolve-command-for-test"
    assert backend.install(provider, {}).state == "failed"


@pytest.mark.parametrize("backend", [LocalBackend(), MCPBackend()])
def test_stdio_lists_tools_with_fixed_args(tmp_path, backend):
    server = tmp_path / "Resolve fixture.py"
    server.write_text(
        "from mcp.server.mcpserver import MCPServer\n"
        "mcp = MCPServer('Resolve')\n"
        "@mcp.tool()\n"
        "def projects() -> str: return 'demo'\n"
        "mcp.run()\n"
    )
    provider = fixture_provider(backend.id, command=sys.executable, args=[str(server)])
    profile = Profile(provider_id=provider.id)
    assert backend.install(provider, {}).state == "succeeded"
    with pytest.raises(ValueError, match="pins its endpoint"):
        backend.run(provider, profile, ["--mcp-stdio", "other"], capture=True)
    with pytest.raises(ValueError, match="another provider"):
        backend.serve_command(provider, Profile(provider_id="local:other"))
    spec = backend.serve_command(provider, profile)
    assert spec.command == sys.executable and spec.args == [str(server)]
    result = backend.run(provider, profile, ["--list", "--compact", "--json"], capture=True)
    assert json.loads(result.stdout) == ["projects"], result.stderr
    assert backend.uninstall(provider, {}).state == "succeeded"


def test_anonymous_upgrade_and_run(upstream):  # noqa: F811
    url, calls = upstream
    backend = MCPBackend()
    assert isinstance(backend, Backend)
    provider = fixture_provider("mcp", url=url + "/mcp", auth_mode="anonymous")
    profile = Profile(provider_id=provider.id)
    assert backend.install(provider, {}).state == "succeeded"
    assert backend.status(provider, profile).installed
    assert backend.auth_status(provider, profile).state == "none"
    assert backend.serve_command(provider, profile).args == ["serve", provider.id, "--profile", profile.name]
    old_command = backend.command(provider)
    pin = records(binding_path("mcp"))[provider.name]["clitw_mcp"]["pin"]
    config = Path(records(binding_path("mcp"))[provider.name]["clitw_mcp"]["config"])
    previous = config.read_bytes()
    provider.install.url = url + "/v2/mcp"
    profile.env["FIXTURE_SECRET"] = "new-endpoint-only"
    assert not backend.status(provider, profile).installed
    with pytest.raises(NotInstalled):
        backend.run(provider, profile, ["--list"], capture=True)
    assert not calls
    assert backend.upgrade(provider, {}).state == "succeeded"
    assert records(binding_path("mcp"))[provider.name]["clitw_mcp"]["pin"] != pin
    assert backend.command(provider)[-1] != old_command[-1]
    result = backend.run(provider, profile, ["--refresh", "--list", "--compact", "--json"], capture=True)
    assert json.loads(result.stdout) == ["ping"], result.stderr
    assert calls[-1][0] == "/v2/mcp"
    assert previous in [p.read_bytes() for p in config.parent.glob("*.json")]
    current = config.read_bytes()
    provider.install.url = "http://invalid.example/mcp"
    assert backend.upgrade(provider, {}).state == "failed"
    assert config.read_bytes() == current
    assert not backend.status(provider, profile).installed
    with pytest.raises(NotInstalled):
        backend.run(provider, profile, ["--list"], capture=True)
    assert backend.uninstall(provider, {}).state == "failed"
    provider.install.url = url + "/v2/mcp"
    assert backend.uninstall(provider, {}).state == "succeeded"


def test_catalog_key_status(monkeypatch):
    backend = MCPBackend()
    provider = load_catalog(include_user=False)["mcp:aimlapi"]
    profile = Profile(provider_id=provider.id)
    monkeypatch.delenv("AIMLAPI_KEY", raising=False)
    assert backend.auth_status(provider, profile).state == "unconfigured"
    profile.env["AIMLAPI_KEY"] = "fixture"
    assert backend.auth_status(provider, profile).state == "unknown"
    assert backend.install(provider, {}).state == "succeeded"
    assert backend.status(provider, profile).installed
    assert backend.skill(provider).markdown


def test_oauth_login_requires_access_and_grant(monkeypatch):
    from clitwy.mcp import login

    backend = MCPBackend()
    provider = load_catalog(include_user=False)["mcp:runway"]
    profile = Profile(provider_id=provider.id)
    assert backend.install(provider, {}).state == "succeeded"
    binding = login.Binding(provider.name, (), url=provider.install.url, profile=profile)
    assert binding.url not in login.PROTECTED_READS
    monkeypatch.setattr(
        login, "packaged_bindings", lambda selected, p: [binding] if (selected, p) == (profile, provider) else []
    )
    monkeypatch.setattr(login, "login", lambda b: True)
    monkeypatch.setattr(login, "saved_grant", lambda b: False)
    monkeypatch.setattr(login, "verify_access", lambda *a, **k: login.Status("public", works=True))
    assert backend.auth_login(provider, profile, {}).state == "failed"
    monkeypatch.setattr(login, "saved_grant", lambda b: True)
    assert backend.auth_login(provider, profile, {}).state == "succeeded"
    monkeypatch.setattr(login, "verify_access", lambda *a, **k: login.Status("failed"))
    assert backend.auth_login(provider, profile, {}).state == "failed"


def test_reused_report_is_private(tmp_path):
    import os

    from clitwy.backends.reports import report

    path = tmp_path / "report.jsonl"
    path.touch()
    path.chmod(0o644)
    assert report(["fixture"], lambda name: {"status": "passed"}, 1, path)["passed"] == 1
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600
