# this_file: tests/test_agents.py
"""Client config goldens, ownership and recovery in temporary homes."""

import json

import pytest

from clitwy.agents.base import client
from clitwy.agents.clients import CLIENTS, skill_dir
from clitwy.core.errors import WriteBlocked

NAME = "clitwy-local-example"
ENTRY = {"command": "clitwy", "args": ["serve", "local:example"]}
GOLDENS = {
    "shared": (
        '{"mcpServers":{"other":{"command":"manual"}}}',
        '{"mcpServers":{"other":{"command":"manual"},"clitwy-local-example":{"command":"clitwy","args":["serve","local:example"]}}}',
    ),
    "codex": (
        '# keep me\n[mcp_servers.other]\ncommand = "manual"\n',
        '# keep me\n[mcp_servers.other]\ncommand = "manual"\n\n[mcp_servers.clitwy-local-example]\ncommand = "clitwy"\nargs = ["serve", "local:example"]\n',
    ),
    "vscode": (
        '{ // keep\n"servers":{"other":{"command":"manual"}, /* x */},}',
        '{ // keep\n"servers":{"other":{"command":"manual"},"clitwy-local-example":{"type":"stdio","command":"clitwy","args":["serve","local:example"]}, /* x */},}',
    ),
    "opencode": (
        '{"mcp":{"other":{"command":"manual"}}}',
        '{"mcp":{"other":{"command":"manual"},"clitwy-local-example":{"type":"local","command":["clitwy","serve","local:example"]}}}',
    ),
}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for key in ("HOME", "USERPROFILE", "APPDATA", "XDG_DATA_HOME", "LOCALAPPDATA"):
        monkeypatch.setenv(key, str(tmp_path))
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "legacy"))
    monkeypatch.chdir(tmp_path)


@pytest.mark.parametrize("agent", CLIENTS)
def test_config_round_trip(agent):
    adapter = client(agent)
    before, after = GOLDENS.get(agent, GOLDENS["shared"])
    adapter.path.parent.mkdir(parents=True, exist_ok=True)
    adapter.path.write_bytes(before.encode())
    assert adapter.detect()
    entry = adapter.launcher("local:example")
    diff = adapter.plan(NAME, entry)
    assert "manual" not in diff.text
    stamp = adapter.apply(diff)
    assert adapter.path.read_bytes() == after.encode()
    assert not adapter.plan(NAME, entry).text
    adapter.remove(NAME)
    assert adapter.read_entries() == {"other": {"command": "manual"}}
    adapter.restore(stamp)
    assert adapter.path.read_bytes() == before.encode()


@pytest.mark.agents
@pytest.mark.parametrize("agent", CLIENTS)
def test_fresh_home(agent, monkeypatch, tmp_path):
    monkeypatch.delenv("CLITW_HOME")
    adapter = client(agent)
    assert adapter.path.is_relative_to(tmp_path)
    assert not adapter.detect()
    adapter.apply(adapter.plan(NAME, adapter.launcher("local:example")))
    assert NAME in adapter.read_entries()
    adapter.restore()
    assert not adapter.path.exists()


def test_scope_and_conflict(tmp_path):
    assert client("claude-code", "project").path == tmp_path / ".mcp.json"
    assert client("vscode", "project").path == tmp_path / ".vscode/mcp.json"
    assert skill_dir("codex") == tmp_path / ".agents/skills"
    assert skill_dir("vscode", "project") == tmp_path / ".github/skills"
    with pytest.raises(ValueError):
        client("windsurf", "project")
    adapter = client("claude-code")
    diff = adapter.plan(NAME, ENTRY)
    before = json.dumps({"mcpServers": {NAME: ENTRY}})
    adapter.path.write_text(before)
    with pytest.raises(WriteBlocked):
        adapter.apply(diff)
    with pytest.raises(WriteBlocked):
        adapter.plan(NAME, ENTRY)
    adapter.remove(NAME)
    assert adapter.path.read_text() == before


def test_jsonc_removal_keeps_comments():
    adapter = client("opencode", "project")
    adapter.path.with_suffix(".jsonc").write_text('{"mcp":{ /* keep */ }}')
    adapter = client("opencode", "project")
    adapter.apply(adapter.plan(NAME, ENTRY))
    adapter.apply(adapter.plan(NAME, {"command": "updated"}))
    adapter.remove(NAME)
    assert adapter.path.read_text() == '{"mcp":{ /* keep */ }}'


def test_trailing_comma_after_comment():
    adapter = client("vscode")
    adapter.apply(adapter.plan(NAME, ENTRY))
    adapter.path.write_text(adapter.path.read_text().replace("}}}", "} /* keep , */ ,}}"))
    adapter.remove(NAME)
    assert "/* keep , */" in adapter.path.read_text()
    assert ",}" not in adapter.path.read_text()


@pytest.mark.parametrize("source", ['{"mcpServers":null}', '{"mcpServers":{},"mcpServers":{}}', '{"private":broken}'])
def test_invalid_config_is_untouched(source):
    adapter = client("claude-code")
    adapter.path.write_text(source)
    with pytest.raises(ValueError, match="Cannot parse"):
        adapter.plan(NAME, ENTRY)
    assert adapter.path.read_text() == source


def test_modified_managed_server_protected():
    adapter = client("claude-code")
    adapter.apply(adapter.plan(NAME, ENTRY))
    adapter.path.write_text(adapter.path.read_text().replace("local:example", "local:changed"))
    adapter.remove(NAME)
    assert "local:changed" in adapter.path.read_text()
    with pytest.raises(WriteBlocked):
        adapter.plan(NAME, ENTRY)
