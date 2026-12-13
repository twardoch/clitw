# this_file: tests/test_agent_service.py
"""Exercise exposure, drift repair and client CLI against isolated state."""

import json

import pytest
from typer.testing import CliRunner

from clitwy.agents import skills
from clitwy.agents.base import client
from clitwy.core.models import SkillDoc
from clitwy.services import agent_service as service


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for name in ("HOME", "USERPROFILE", "XDG_DATA_HOME", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("OCTEN_API_KEY", "synthetic-do-not-export")
    monkeypatch.chdir(tmp_path)


def test_matrix(monkeypatch):
    monkeypatch.setattr(skills, "document", lambda p: SkillDoc(name="octen", markdown="example"))
    targets = ["codex", "cursor"]
    for mode in ("mcp", "both", "skill", "none"):
        result = service.expose("mcp:octen", targets, mode)
        assert len(result) == 2
        status = service.status(targets)
        assert [row["mode"] for row in status] == ([] if mode == "none" else [mode, mode])
        for agent in targets:
            assert "synthetic-do-not-export" not in client(agent).path.read_text()
        assert all(not row["diff"] for row in service.expose("mcp:octen", targets, mode))


def test_sync_and_restore():
    targets = ["claude-code"]
    adapter = client("claude-code")
    result = service.expose("mcx-octen-mcpk", targets, dry_run=True)
    assert "@@" in result[0]["diff"]
    assert not adapter.path.exists()
    service.expose("mcp:octen", targets)
    before = adapter.read_entries()
    adapter.path.write_text("{}")
    assert service.status(targets)[0]["drift"]
    service.sync(targets)
    assert adapter.read_entries() == before
    service.unexpose("mcp:octen", targets)
    assert not adapter.read_entries()
    adapter.restore()
    assert adapter.read_entries() == before


def test_foreign_slipway_and_duplicates():
    adapter = client("claude-code")
    manual = {"command": "npx", "args": ["-y", "@thenavidm/bluesky-mcp-cli"]}
    entries = {"manual": manual, "second": {"command": "bluesky-mcp"}}
    adapter.path.write_text(json.dumps({"mcpServers": entries}))
    reports = service.doctor(["claude-code"])
    assert len(reports) == 2
    assert all(r["foreign"] and r["duplicate"] and r["slipway"] for r in reports)
    service.expose("navidm:bluesky", ["claude-code"])
    reports = service.doctor(["claude-code"])
    assert len(reports) == 3 and all(row["duplicate"] for row in reports)
    service.unexpose("navidm:bluesky", ["claude-code"])
    assert adapter.read_entries() == entries


def test_cli():
    from clitwy.cli import app

    def invoke(*args):
        result = CliRunner().invoke(app, ["agent", *args])
        assert result.exit_code == 0, (result.output, result.exception)
        return result.stdout

    assert "claude-code" in invoke("ls")
    args = ["mcp:octen", "--to", "claude-code"]
    assert "@@" in invoke("expose", *args, "--as", "mcp", "--dry-run")
    invoke("expose", *args)
    assert "mcp:octen" in invoke("status")
    invoke("doctor")
    invoke("sync")
    invoke("unexpose", *args)
    invoke("restore", "claude-code")
    assert "mcp:octen" in invoke("status")
    invoke("expose", "clitwy", "--as", "skill")
    assert skills.installed("clitwy", "codex")


def test_project_named_profile(monkeypatch):
    from clitwy.core.models import Profile
    from clitwy.secrets.profiles import save_profile

    save_profile(Profile(provider_id="mcp:octen", name="work", env={"OCTEN_API_KEY": "profile-secret"}))
    rows = service.expose("mcp:octen", ["claude-code", "vscode"], scope="project", profile="work")
    for row in rows:
        adapter = client(row["agent"], "project")
        assert "profile-secret" not in adapter.path.read_text() + row["diff"]
        entry = adapter.read_entries()["clitwy-mcp-octen"]
        assert entry["args"] == ["serve", "mcp:octen", "--profile", "work"]
    assert all(not row["diff"] for row in service.sync(scope="project"))


def test_conflicting_server_blocks_multi_agent():
    from clitwy.core.errors import WriteBlocked

    manual = {"clitwy-mcp-octen": {"command": "manual"}}
    client("claude-code").path.write_text(json.dumps({"mcpServers": manual}))
    with pytest.raises(WriteBlocked):
        service.expose("mcp:octen", ["cursor", "claude-code"])
    assert not client("cursor").detect()
