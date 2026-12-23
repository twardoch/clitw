# this_file: tests/test_notices.py
"""Exercise the 2.x migration boundary through the public entry points."""

import json
import os
import subprocess
import sys

import pytest

from clitwy.shims import ALIASES, create, outfile, render


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.null.Keyring")
    monkeypatch.delenv("CLITW_HOME", raising=False)


def invoke(*args):
    return subprocess.run(
        [sys.executable, "-m", "clitwy", *args], capture_output=True, text=True, check=True, timeout=20
    )


def test_prompt_once_per_shell_until_migration(tmp_path):
    assert "migrate" not in invoke("--version").stderr
    (tmp_path / "registry").mkdir()
    (tmp_path / "registry/baked.json").write_text("{}")
    assert invoke("--help").stderr.count("clitwy migrate") == 1
    assert not invoke("--version").stderr
    assert not invoke("migrate", "--auto").stderr
    assert (tmp_path / ".migrated-3").exists()


@pytest.mark.parametrize("name", ALIASES)
def test_retired_shims_warn_once(tmp_path, name):
    dest = outfile(tmp_path, name)
    create(dest, render(name))
    result = subprocess.run([dest, "--help"], check=True, capture_output=True, text=True, timeout=20)
    assert result.stderr.count("3.1") == 1 and name in result.stderr
    assert "deprecated" not in result.stdout


def test_old_environment_notice_never_prints_values(tmp_path, monkeypatch):
    monkeypatch.setenv("CLITW_DOTENV", "never-print-me")
    current = tmp_path / "new"
    current.write_text("MY_FIXTURE=value")
    monkeypatch.setenv("CLITWY_DOTENV", str(current))
    from clitwy.credentials import available_keys

    assert available_keys()["MY_FIXTURE"] == "value"
    result = invoke("--json", "migrate", "--dry-run")
    assert "CLITW_DOTENV" in json.loads(result.stdout)["state"]["legacy_env"]
    assert result.stderr.count("3.1") == 1
    assert "never-print-me" not in result.stdout + result.stderr


def test_missing_shim_target_repairs_other_commands_without_importing_keys(tmp_path):
    public = tmp_path / "test-bin"
    missing = "mcx-archive-wayback-api"
    command = outfile(public, missing)
    create(command, render(missing))
    keys = tmp_path / "credentials.json"
    content = '{"MY_FIXTURE":"private-test-value"}'
    keys.write_text(content)
    keys.chmod(0o600)
    foreign = outfile(public, "tw-groups")
    foreign.write_bytes(b"foreign")
    result = subprocess.run([command, "--list", "--json"], capture_output=True, text=True, check=True, timeout=20)
    assert json.loads(result.stdout)[0]["path"] == "/wayback/available"
    assert outfile(public, "tw-doctor").is_file(), result.stderr
    assert foreign.read_bytes() == b"foreign" and keys.read_text() == content
    assert "private-test-value" not in result.stdout + result.stderr


def test_new_install_needs_no_migration(tmp_path):
    invoke("openapi", "install", "mcx-archive-wayback-api")
    assert (tmp_path / "registry/openapi.json").exists()
    assert "clitwy migrate" not in invoke("--version").stderr


def test_tw_run_alias_warns_once():
    result = invoke("run", "tw-archive-wayback-api", "--list", "--json")
    assert result.stderr.count("3.1") == 1
    assert json.loads(result.stdout)[0]["path"] == "/wayback/available"


def test_help_uses_selected_home(tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "credentials.json").write_text("{}")
    assert invoke("--home", str(other), "--help").stderr.count("clitwy migrate") == 1
    assert not (tmp_path / ".migration-prompt").exists()


def test_new_mcp_install_creates_registry_before_lock():
    invoke("install", "mcp:deepwiki-github-search")
    assert "clitwy migrate" not in invoke("status").stderr


def test_new_noninteractive_flag_takes_precedence(monkeypatch):
    from clitwy.mcp.config import noninteractive

    monkeypatch.setenv("CLITW_MCP_NONINTERACTIVE", "1")
    monkeypatch.delenv("CLITWY_MCP_NONINTERACTIVE", raising=False)
    assert noninteractive()
    monkeypatch.setenv("CLITWY_MCP_NONINTERACTIVE", "0")
    assert not noninteractive()


def test_interleaved_shells_each_see_one_prompt(tmp_path, monkeypatch, capsys):
    from clitwy.notices import prompt

    (tmp_path / "credentials.json").write_text("{}")
    parents = iter([123, 456, 123])
    monkeypatch.setattr("os.getppid", lambda: next(parents))
    for _ in range(3):
        prompt()
    assert capsys.readouterr().err.count("clitwy migrate") == 2


def test_shell_when_windows_launchers_intervene_then_identifies_their_parent(monkeypatch):
    import psutil

    from clitwy import notices

    command = os.path.abspath("/tools/clitwy")
    tree = {3: (sys.executable, 2), 2: (command + ".exe", 1), 1: ("/bin/shell", None)}

    class Process:
        def __init__(self, pid):
            if pid not in tree:
                raise psutil.NoSuchProcess(pid)
            self.pid = pid

        def exe(self):
            return tree[self.pid][0]

        def parent(self):
            return Process(tree[self.pid][1])

    monkeypatch.setattr(psutil, "Process", Process)
    monkeypatch.setattr(sys, "argv", [command])
    monkeypatch.setattr(notices.os, "name", "nt")
    for parent, shell in ((3, 1), (1, 1), (99, 99)):
        monkeypatch.setattr(notices.os, "getppid", lambda parent=parent: parent)
        assert notices._shell() == shell
