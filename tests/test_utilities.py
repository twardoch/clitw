# this_file: tests/test_utilities.py
"""Exercise the auxiliary CLIs through their public argv dispatcher, without provider access."""

import json
import os
import sys
from pathlib import Path

import pytest
import yaml

from clitwy import paths
from clitwy.utilities import cli


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "clitwy"))
    monkeypatch.setenv("CLITW_ENV_FILE", str(tmp_path / "dotenv"))


def test_groups_disk_round_trip_and_wildcard(tmp_path, capsys):
    cfg = tmp_path / "mcp_config.json"
    cfg.write_text(
        json.dumps({"api_key": "fixture-value", "mcpServers": [{"name": n, "enabled": False} for n in ("a", "b", "c")]})
    )
    tags = tmp_path / "mcpp.yaml"
    tags.write_text("a: [art]\nb: ['*']\n")
    cmd = ["groups", "--bridge-dir", str(tmp_path)]
    assert cli(cmd + ["list"]) == cli(cmd + ["tag"]) == 0
    initial = cfg.read_bytes()
    assert cli(cmd + ["tag", "undefined"]) == 1 and cfg.read_bytes() == initial
    assert cli(cmd + ["scan"]) == 0 and yaml.safe_load(tags.read_text())["c"] == ["new"]
    assert cli(cmd + ["on", "@art"]) == 0
    assert [s["enabled"] for s in json.loads(cfg.read_text())["mcpServers"]] == [True, True, False]
    assert cli(cmd + ["off", ""]) == 0
    assert [s["enabled"] for s in json.loads(cfg.read_text())["mcpServers"]] == [True, True, False]
    assert cli(cmd + ["all"]) == cli(cmd + ["off", "b"]) == cli(cmd + ["tag", "new"]) == 0
    assert [s["enabled"] for s in json.loads(cfg.read_text())["mcpServers"]] == [False, True, True]
    assert cli(cmd + ["off"]) == 0 and not any(s["enabled"] for s in json.loads(cfg.read_text())["mcpServers"])
    assert "fixture-value" not in capsys.readouterr().out


def _proxy(directory, name="a", enabled=True):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "mcp_config.json").write_text(json.dumps({"mcpServers": [{"name": name, "enabled": enabled}]}))
    return directory


@pytest.fixture
def no_discovery(tmp_path, monkeypatch):
    from clitwy.utilities import groups

    monkeypatch.delenv("CLITW_MCPROXY_DIR", raising=False)
    monkeypatch.setattr(groups, "DEFAULT_BRIDGE", tmp_path / "absent")


def test_groups_without_any_directory_explains_how_to_supply_one(no_discovery, capsys):
    assert cli(["groups"]) == 2
    assert "supply --bridge-dir once" in capsys.readouterr().err


def test_groups_remembers_a_valid_bridge_dir_for_bare_runs(tmp_path, no_discovery, capsys):
    bridge = _proxy(tmp_path / "proxy")
    assert cli(["groups", "--bridge-dir", str(bridge), "tag"]) == 0
    capsys.readouterr()
    assert cli(["groups"]) == 0
    assert capsys.readouterr().out == "a\ton\n"


def test_groups_does_not_remember_a_directory_without_configuration(tmp_path, no_discovery):
    assert cli(["groups", "--bridge-dir", str(tmp_path / "typo")]) == 1
    assert not (paths.home() / "groups.json").exists()


def test_groups_ignores_stale_or_corrupt_memory_and_uses_default(tmp_path, monkeypatch, capsys):
    from clitwy.utilities import groups

    monkeypatch.delenv("CLITW_MCPROXY_DIR", raising=False)
    monkeypatch.setattr(groups, "DEFAULT_BRIDGE", _proxy(tmp_path / "default", "b", False))
    paths.home().mkdir(parents=True, exist_ok=True)
    memory = paths.home() / "groups.json"
    memory.write_text(json.dumps({"bridge_dir": str(tmp_path / "gone")}))
    assert cli(["groups"]) == 0
    captured = capsys.readouterr()
    assert captured.out == "b\toff\n" and "Ignoring remembered" in captured.err
    memory.write_text("{")
    assert cli(["groups"]) == 0 and capsys.readouterr().out == "b\toff\n"


def test_groups_environment_wins_over_memory_and_is_not_stored(tmp_path, monkeypatch, capsys, no_discovery):
    remembered = _proxy(tmp_path / "remembered", "r")
    assert cli(["groups", "--bridge-dir", str(remembered)]) == 0
    monkeypatch.setenv("CLITW_MCPROXY_DIR", str(_proxy(tmp_path / "env", "e")))
    capsys.readouterr()
    assert cli(["groups"]) == 0 and capsys.readouterr().out == "e\ton\n"
    assert json.loads((paths.home() / "groups.json").read_text())["bridge_dir"] == str(remembered.resolve())


def test_groups_environment_still_supplies_tags_with_explicit_config(tmp_path, monkeypatch, capsys):
    env = _proxy(tmp_path / "env")
    (env / "mcpp.yaml").write_text("a: [web]\n")
    other = _proxy(tmp_path / "other")
    monkeypatch.setenv("CLITW_MCPROXY_DIR", str(env))
    assert cli(["groups", "--config", str(other / "mcp_config.json"), "tag"]) == 0
    assert capsys.readouterr().out == "web: a\n"


def test_groups_md_flag_works_after_subcommand_and_rejects_writes(tmp_path, no_discovery, capsys):
    bridge = _proxy(tmp_path / "proxy")
    assert cli(["groups", "--bridge-dir", str(bridge), "list", "--md"]) == 0
    assert capsys.readouterr().out == "## a\n\n- **State:** on\n"
    assert cli(["groups", "--md", "on", "a"]) == 2
    assert cli(["groups", "--bridge-dir", str(bridge), "tag", "--md", "web"]) == 2


def test_groups_empty_listing_prints_nothing(tmp_path, no_discovery, capsys):
    bridge = tmp_path / "empty"
    bridge.mkdir()
    (bridge / "mcp_config.json").write_text(json.dumps({"mcpServers": []}))
    assert cli(["groups", "--bridge-dir", str(bridge)]) == 0
    assert capsys.readouterr().out == ""
    assert cli(["groups", "--bridge-dir", str(bridge), "--md"]) == 0
    assert capsys.readouterr().out == "No servers configured.\n"
    assert cli(["groups", "--bridge-dir", str(bridge), "tag", "--md"]) == 0
    assert capsys.readouterr().out == "No tags defined.\n"


def test_doctor_checks_command_help_without_executing_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CLITW_HOME", str(tmp_path))
    paths.registry_dir().mkdir()
    paths.bin_dir().mkdir()
    calls = tmp_path / "calls"
    shim = paths.provider_path("tw-fixture")
    shim.write_text(
        f"#!{sys.executable}\nimport sys\nwith open({str(calls)!r},'a') as f: print(sys.argv[1:],file=f)\nprint('[\"remove-everything\"]')\n"
    )
    shim.chmod(0o755)
    (paths.registry_dir() / "openapi.json").write_text('{"tw-fixture":{},"missing":{}}')
    assert cli(["doctor", "--only", "fixture", "--kind", "spec"]) == 0
    assert calls.read_text().splitlines() == ["['--list', '--compact', '--json']", "['remove-everything', '--help']"]
    assert cli(["doctor", "--only", "missing"]) == 1
    # On Windows Python starts the wrapper, and reports the missing file itself.
    assert ("exit 2" if os.name == "nt" else "FileNotFoundError") in capsys.readouterr().out


@pytest.mark.skipif(os.name == "nt", reason="Python has no Unix socket server on Windows")
def test_groups_unix_socket_get_and_patch(tmp_path, monkeypatch, capsys):
    import socketserver
    import threading
    from http.server import BaseHTTPRequestHandler

    class Bridge(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            assert self.headers["X-API-Key"] == "test-key" and self.path == "/api/v1/config"
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"data":{"config":{"mcpServers":[{"name":"remote","enabled":false}]}}}')

        def do_PATCH(self):
            self.server.body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"data":{"requires_restart":true}}')

    import tempfile

    # macOS sockaddr_un has a short path limit, so allocate the socket directly under /tmp.
    with tempfile.TemporaryDirectory(dir="/tmp") as short:
        socket_path = Path(short) / "bridge.sock"
        with socketserver.UnixStreamServer(str(socket_path), Bridge) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            cfg = tmp_path / "mcp_config.json"
            original = '{"api_key":"test-key","mcpServers":[]}'
            cfg.write_text(original)
            try:
                assert cli(["groups", "--config", str(cfg), "--socket", str(socket_path), "on", "remote"]) == 0
                assert cfg.read_text() == original
                assert server.body == {"mcpServers": [{"name": "remote", "enabled": True}]}
                assert "Restart" in capsys.readouterr().out
            finally:
                server.shutdown()
                thread.join()


def test_groups_markdown_list_and_tags(tmp_path, capsys):
    (tmp_path / "mcp_config.json").write_text(json.dumps({"mcpServers": [{"name": "a|b", "enabled": True}]}))
    (tmp_path / "mcpp.yaml").write_text("a|b: [web]\n")
    assert cli(["groups", "--bridge-dir", str(tmp_path), "--md", "list"]) == 0
    assert capsys.readouterr().out == "## a\\|b\n\n- **State:** on\n"
    assert cli(["groups", "--bridge-dir", str(tmp_path), "--md", "tag"]) == 0
    assert capsys.readouterr().out == "## web\n\n- a\\|b\n"
