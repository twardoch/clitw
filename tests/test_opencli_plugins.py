# this_file: tests/test_opencli_plugins.py
"""Exercise runtime adapters separately from the static OpenCLI catalog."""

import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clitwy.backends.opencli import OpenCLIBackend, runtime
from clitwy.cli import app
from clitwy.core.errors import WriteBlocked
from clitwy.core.models import Profile, RunResult
from clitwy.secrets.profiles import save_profile


@pytest.fixture
def calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    save_profile(Profile(provider_id="opencli:flow", name="work", opencli_profile="office", env={"EXAMPLE": "hidden"}))
    script = tmp_path / "fake.py"
    script.write_text("""
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
with Path(__file__).with_name("calls").open("a") as log:
    print(json.dumps(args), file=log)
if "list" in args:
    result = {"commands": [
        {"command": "flow models-old", "access": "write"},
        {"command": "flow models", "access": os.getenv("LIST_ACCESS", "read")},
    ]}
elif "--help" in args:
    result = {"site": "flow", "name": "models", "access": os.getenv("LIVE_ACCESS", "read")}
else:
    result = {"example": os.getenv("EXAMPLE")}
print(json.dumps(result))
""")
    monkeypatch.setattr(runtime, "command", lambda: [sys.executable, str(script)])
    return tmp_path / "calls"


def test_read_when_named_profile_then_pass_arguments_and_mask(calls: Path) -> None:
    result = CliRunner().invoke(app, ["--profile", "work", "opencli", "run", "flow", "models", "--raw"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {"example": "[REDACTED]"}
    commands = [json.loads(line) for line in calls.read_text().splitlines()]
    assert all(c[:2] == ["--profile", "office"] for c in commands)
    assert commands[-1][2:] == ["flow", "models", "--raw", "-f", "json"]


def test_write_when_permission_required_then_only_explicit_flag_runs(
    calls: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LIST_ACCESS", "write")
    monkeypatch.setenv("LIVE_ACCESS", "write")
    cli = CliRunner()
    with pytest.raises(WriteBlocked):
        OpenCLIBackend().run_plugin("flow", "models", ["--allow-write"])
    denied = cli.invoke(app, ["--json", "opencli", "run", "flow", "models", "--allow-write"])
    assert denied.exit_code == 77 and "--allow-write" in denied.output
    assert all("list" in line or "--help" in line for line in calls.read_text().splitlines())
    allowed = cli.invoke(app, ["opencli", "run", "--allow-write", "flow", "models"])
    assert allowed.exit_code == 0, allowed.output
    assert json.loads(calls.read_text().splitlines()[-1]) == ["flow", "models", "-f", "json"]


@pytest.mark.parametrize("access", ["unknown", "write", ""])
def test_access_when_invalid_or_changed_then_block_even_with_permission(
    calls: Path, monkeypatch: pytest.MonkeyPatch, access: str
) -> None:
    monkeypatch.setenv("LIVE_ACCESS", access)
    with pytest.raises(WriteBlocked):
        OpenCLIBackend().run_plugin("flow", "models", [], allow_write=True)
    assert len(calls.read_text().splitlines()) == 2


@pytest.mark.parametrize(("site", "command"), [("gsc", "sites"), ("github", "login"), ("flow", "--help")])
def test_plugin_when_missing_bundled_or_option_then_never_execute(calls: Path, site: str, command: str) -> None:
    with pytest.raises(WriteBlocked):
        OpenCLIBackend().run_plugin(site, command, [], allow_write=True)
    assert not calls.exists() or all("list" in line for line in calls.read_text().splitlines())


def test_settings_when_runtime_site_then_discover_and_use_profile(calls: Path) -> None:
    cli = CliRunner()
    result = cli.invoke(app, ["profile", "add", "opencli:flow", "demo", "--opencli-profile", "browser"])
    assert result.exit_code == 0, result.output
    result = cli.invoke(app, ["--profile", "demo", "env", "set", "EXAMPLE", "private", "--provider", "opencli:flow"])
    assert result.exit_code == 0 and "private" not in result.output
    result = cli.invoke(app, ["--profile", "demo", "opencli", "run", "flow", "models"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {"example": "[REDACTED]"}
    assert json.loads(calls.read_text().splitlines()[-1])[:2] == ["--profile", "browser"]
    assert cli.invoke(app, ["profile", "add", "opencli:unknown", "demo"]).exit_code != 0


def test_settings_when_help_or_static_then_no_runtime_lookup(calls: Path) -> None:
    cli = CliRunner()
    for args in (["profile", "add", "--help"], ["opencli", "run", "--help"], ["profile", "ls", "opencli:github"]):
        assert cli.invoke(app, args).exit_code == 0
    assert cli.invoke(app, ["profile", "ls", "mcp:unknown"]).exit_code != 0
    assert not calls.exists()


def test_plugin_discovery_rejects_bad_origin_access_and_bundled_commands() -> None:
    rows = [
        {"command": "github old", "access": "read"},
        {"command": "github builtin", "origin": "builtin", "access": "read"},
        {"command": "github unsafe", "access": "unknown"},
        {"command": "github missing"},
        {"command": "github local", "origin": "user", "access": "read"},
        {"command": "github extra", "origin": "plugin", "access": "write"},
    ]
    assert runtime.plugin_commands("github", rows, {"old"}) == [
        {"name": "local", "access": "read"},
        {"name": "extra", "access": "write"},
    ]


def test_commands_when_local_plugin_spans_sites_then_list_only_runtime_names(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    pages = {
        "0": {
            "commands": [
                {"command": "github login", "access": "write"},
                {"command": "demo view", "access": "read", "description": "private"},
            ],
            "nextOffset": 2,
        },
        "2": {
            "commands": [
                {"command": "demo-two send", "access": "write", "origin": "plugin"},
                {"command": "demo hidden", "access": "read", "origin": "builtin"},
                {"command": "bad/path view", "access": "read"},
                None,
                {"command": 1},
            ]
        },
    }

    def invoke(args: list[str], **kwargs: object) -> RunResult:
        calls.append(args)
        assert args[0] == "list"
        if "--catalog" in args:
            return RunResult(exit_code=2, data={"error": {"code": "commander.unknownOption", "message": "--catalog"}})
        return RunResult(exit_code=0, data=pages[args[args.index("--offset") + 1]])

    monkeypatch.setattr(runtime, "invoke", invoke)
    cli = CliRunner()
    result = cli.invoke(app, ["--json", "opencli", "commands"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == [
        {"site": "demo", "name": "view", "access": "read"},
        {"site": "demo-two", "name": "send", "access": "write"},
    ]
    calls.clear()
    assert cli.invoke(app, ["opencli", "commands", "demo"]).stdout == "demo view\tread\n"
    assert [args[:3] for args in calls] == [["list", "--site", "demo"]] * 2
    pages["2"]["nextOffset"] = 2
    failed = cli.invoke(app, ["opencli", "commands"])
    assert failed.exit_code == 1 and "Invalid OpenCLI list offset" in failed.output
    monkeypatch.setattr(runtime, "MAX_LIST_PAGES", 1)
    failed = cli.invoke(app, ["opencli", "commands"])
    assert failed.exit_code == 1 and "page limit" in failed.output


def test_commands_when_native_catalog_then_hide_ambiguous_and_invalid_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [
        {"site": "demo", "name": "show", "access": "read", "path": "private"},
        {"site": "demo", "name": "other", "access": "read"},
        {"site": "demo", "name": "other", "access": "write"},
        {"site": "demo", "name": "unknown", "access": "unknown"},
        {"site": "demo", "name": None, "access": "read"},
        {},
    ]
    monkeypatch.setattr(runtime, "invoke", lambda *a, **kw: RunResult(exit_code=0, data=rows))
    result = CliRunner().invoke(app, ["opencli", "commands"])
    assert result.exit_code == 0 and result.stdout == "demo show\tread\n"
    assert CliRunner().invoke(app, ["opencli", "commands", "bad/site"]).exit_code == 78
