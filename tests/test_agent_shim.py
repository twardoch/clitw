# this_file: tests/test_agent_shim.py
"""Run the real MCP client against isolated clitwy children."""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters, stdio_client
from test_mcp import upstream  # noqa: F401
from test_mcp_backend import fixture_provider

from clitwy.agents.shim import _remote, native_entry, serve
from clitwy.backends.local import LocalBackend
from clitwy.core.catalog import load_catalog, overlay_path
from clitwy.core.errors import AuthRequired, BridgeUnavailable, Unconfigured
from clitwy.core.models import Profile, Provider
from clitwy.secrets.profiles import save_profile


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("HOME", "XDG_DATA_HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(key, str(tmp_path))
    # platformdirs asks the Windows shell, which ignores LOCALAPPDATA.
    monkeypatch.setenv("WIN_PD_OVERRIDE_LOCAL_APPDATA", str(tmp_path))
    monkeypatch.delenv("CLITW_DOTENV", raising=False)
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "state"))


def register(provider: Provider) -> None:
    path = overlay_path()
    assert path.is_relative_to(Path.home())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"providers": [provider.model_dump(mode="json")]}))


async def ping(provider: Provider, state_key: str = "CLITWY_HOME") -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "clitwy", "serve", provider.id, "--profile", "work"],
        env={
            k: os.environ[k]
            for k in (
                state_key,
                "XDG_DATA_HOME",
                "APPDATA",
                "LOCALAPPDATA",
                "USERPROFILE",
                "WIN_PD_OVERRIDE_LOCAL_APPDATA",
            )
        },
    )
    async with asyncio.timeout(15), stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        assert [tool.name for tool in (await client.list_tools()).tools] == ["ping"]
        assert (await client.call_tool("ping", {})).content[0].text == "pong"


def test_bridge_with_named_profile(upstream):  # noqa: F811
    url, calls = upstream
    provider = fixture_provider("mcp", url=url + "/mcp", auth_mode="key", auth_env="FIXTURE_KEY")
    register(provider)
    with pytest.raises(Unconfigured):
        serve(provider.id)
    assert not calls
    save_profile(Profile(provider_id=provider.id, name="work", env={"FIXTURE_KEY": "fixture-only"}))
    assert native_entry(provider, "codex", "work") is None
    asyncio.run(ping(provider))
    assert calls and all(call[2] == "Bearer fixture-only" for call in calls)


def test_exec_stdio_with_named_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("CLITWY_HOME")
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "legacy"))
    script = tmp_path / "fixture server.py"
    script.write_text(
        "import os\nfrom mcp.server.mcpserver import MCPServer\n"
        "server = MCPServer('fixture')\n"
        "@server.tool()\ndef ping() -> str: return os.environ['FIXTURE_RESPONSE']\n"
        "server.run()\n"
    )
    provider = fixture_provider(command=sys.executable, args=[str(script)])
    register(provider)
    assert LocalBackend().install(provider, {}).state == "succeeded"
    save_profile(Profile(provider_id=provider.id, name="work", env={"FIXTURE_RESPONSE": "pong"}))
    asyncio.run(ping(provider, "CLITW_HOME"))


def test_native_headers_only_reference_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    provider = next(p for p in load_catalog(include_user=False).values() if p.name == "mcx-octen-mcpk")
    monkeypatch.setenv("OCTEN_API_KEY", "fixture-only")
    for agent, reference in {
        "codex": "OCTEN_API_KEY",
        "claude-code": "${OCTEN_API_KEY}",
        "cursor": "${env:OCTEN_API_KEY}",
        "vscode": "${env:OCTEN_API_KEY}",
        "opencode": "{env:OCTEN_API_KEY}",
    }.items():
        entry = native_entry(provider, agent, "default")
        output = tmp_path / f"{agent}.json"
        output.write_text(json.dumps(entry))
        assert reference in output.read_text() and "fixture-only" not in output.read_text()
    for agent in ("claude-desktop", "windsurf", "gemini"):
        assert native_entry(provider, agent, "default") is None
    monkeypatch.delenv("OCTEN_API_KEY")
    assert native_entry(provider, "codex", "default") is None


def test_remote_credentials_and_private_failures(monkeypatch: pytest.MonkeyPatch):
    provider = fixture_provider("mcp", url="https://example.test/mcp", auth_mode="key", auth_env="FIXTURE_KEY")
    selected = Profile(provider_id=provider.id, env={"FIXTURE_KEY": "a+b"})
    spec = provider.install
    spec.auth_style = "basic"
    assert _remote(provider, spec, selected)[2] == {"Authorization": "Basic YSti"}
    spec.auth_style = "query:token"
    assert _remote(provider, spec, selected)[0].endswith("?token=a%2Bb")
    register(provider)
    save_profile(selected)

    async def unavailable(url: str, protocol: str, headers: dict[str, str]) -> None:
        raise OSError(url)

    monkeypatch.setattr("clitwy.agents.shim._bridge", unavailable)
    with pytest.raises(BridgeUnavailable) as failure:
        serve(provider.id)
    assert "a%2Bb" not in str(failure.value)
    spec.auth_env = spec.auth_style = None
    spec.auth_mode = "oauth"
    with pytest.raises(AuthRequired):
        _remote(provider, spec, selected)
