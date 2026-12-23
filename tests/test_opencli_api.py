# this_file: tests/test_opencli_api.py
"""Exercise clitwy.opencli against a fake OpenCLI. Nothing is installed or contacted."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clitwy import opencli
from clitwy.cli import app
from clitwy.cli.commands import opencli as commands
from clitwy.core.models import RunResult
from clitwy.opencli import Installation, OpenCLI, OpenCLIError, ProfileError

FAKE = """
import json, sys
from pathlib import Path
here = Path(__file__).parent
state = json.loads((here / "state.json").read_text())
args = sys.argv[1:]
with (here / "calls").open("a") as log:
    print(json.dumps(args), file=log)
profile = None
if args[:1] == ["--profile"]:
    profile, args = args[1], args[2:]
rows = [{"contextId": i, "alias": a, "connected": c, "default": d} for i, a, c, d in state["profiles"]]
def done(data, code=0):
    print(json.dumps({"ok": True, "data": data} if code == 0 else {"ok": False, "error": data}))
    sys.exit(code)
if args[:2] == ["daemon", "status"]:
    live = [{"contextId": r["contextId"], "extensionConnected": True} for r in rows if r["connected"]]
    done({"uptime": state.get("uptime", 100), "profiles": live})
if args[:2] == ["profile", "list"]:
    done({"profiles": rows})
if "--help" in args:
    print(json.dumps({"browser": args[0] != "news"}))
    sys.exit()
if args[0] == "slow":
    import time
    time.sleep(20)
if args[0] == "echo":
    print(sys.stdin.read() + "|" + " ".join(args[1:]))
    sys.exit(7)
if args[0] == "bad":
    done({"code": "AUTH_REQUIRED", "message": "Signed out", "hint": "Sign in", "exitCode": 77}, 77)
if args[0] == "owner":
    if profile == "aaa":
        done({"code": "AUTH_REQUIRED", "message": "Signed out", "exitCode": 77}, 77)
    done([{"id": profile}])
done({"profile": profile, "args": args})
"""
ONE = [["aaa", None, True, False]]
TWO = [["aaa", "home", True, False], ["bbb", "office", True, False], ["ccc", "old", False, False]]


class Fake:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        (folder / "fake.py").write_text(FAKE)
        self.profiles(ONE)

    def profiles(self, rows: list, **state: object) -> None:
        (self.folder / "state.json").write_text(json.dumps({"profiles": rows, **state}))

    @property
    def calls(self) -> list[list[str]]:
        return [json.loads(line) for line in (self.folder / "calls").read_text().splitlines()]


@pytest.fixture
def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Fake:
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "state"))
    for key in ("OPENCLI_PROFILE", "OPENCLI_CDP_ENDPOINT"):
        monkeypatch.delenv(key, raising=False)
    script = tmp_path / "fake.py"
    found = Installation(script, "2.2.0", (sys.executable, str(script)))
    monkeypatch.setattr(opencli, "find", lambda: found)
    monkeypatch.setattr(opencli, "_install", lambda *_: pytest.fail("tried to install"))
    monkeypatch.setattr(opencli, "open_store", lambda *_: pytest.fail("opened a browser"))
    monkeypatch.setattr(opencli.time, "sleep", lambda _: None)
    return Fake(tmp_path)


def test_run_when_one_profile_then_one_check_and_decoded_data(fake: Fake) -> None:
    client = OpenCLI()
    assert client.run("site", "view", "--", "-x").data == {"profile": None, "args": ["site", "view", "--", "-x"]}
    assert fake.calls == [["daemon", "status"], ["site", "view", "--", "-x"]]


@pytest.mark.parametrize("args", [["list"], ["--version"], ["site", "view", "--help"], ["doctor"], []])
def test_choose_when_no_browser_is_needed_then_no_lookup(fake: Fake, args: list[str]) -> None:
    assert OpenCLI().choose(args) is None
    assert not (fake.folder / "calls").exists()


def test_run_when_several_profiles_then_error_lists_choices(fake: Fake) -> None:
    fake.profiles(TWO)
    with pytest.raises(ProfileError) as caught:
        OpenCLI().run("site", "view")
    assert caught.value.code == "PROFILE_REQUIRED"
    assert [p.name for p in caught.value.profiles] == ["home", "office"]
    assert "clitwy opencli use home --site site" in str(caught.value)
    assert ["site", "view"] not in fake.calls
    # A command without a browser is unaffected.
    assert OpenCLI().run("news", "top").data["profile"] is None


def test_choose_when_several_ways_then_nearest_wins(fake: Fake, monkeypatch: pytest.MonkeyPatch) -> None:
    fake.profiles(TWO)
    client = OpenCLI()
    client.remember("office", "site")
    assert client.run("site", "view").data["profile"] == "bbb"
    monkeypatch.setenv("OPENCLI_PROFILE", "home")
    assert OpenCLI().run("site", "view").data["profile"] == "home"
    assert OpenCLI("bbb").run("site", "view").data["profile"] == "bbb"
    assert OpenCLI("bbb").run("site", "view", profile="aaa").data["profile"] == "aaa"
    assert OpenCLI("bbb").run("--profile", "aaa", "site", "view").data["profile"] == "aaa"


def test_choose_when_opencli_has_default_then_leave_it(fake: Fake) -> None:
    fake.profiles([["aaa", None, True, False], ["bbb", None, True, True]])
    assert OpenCLI().run("site", "view").data["profile"] is None


@pytest.mark.parametrize("name", ["old", "missing"])
def test_run_when_profile_not_connected_then_fail_at_once(fake: Fake, name: str) -> None:
    fake.profiles(TWO)
    with pytest.raises(ProfileError, match="Connected: home, office") as caught:
        OpenCLI(name).run("site", "view")
    assert caught.value.code == "PROFILE_NOT_CONNECTED"
    assert not any("site" in call and "--help" not in call for call in fake.calls)


def test_connected_when_daemon_just_started_then_wait_for_the_rest(fake: Fake, monkeypatch: pytest.MonkeyPatch) -> None:
    fake.profiles(ONE, uptime=0.1)
    monkeypatch.setattr(opencli.time, "sleep", lambda _: fake.profiles(TWO, uptime=1))
    with pytest.raises(ProfileError) as caught:
        OpenCLI().run("site", "view")
    assert len(caught.value.profiles) == 2


def test_errors_keep_code_hint_and_result(fake: Fake) -> None:
    with pytest.raises(OpenCLIError) as caught:
        OpenCLI().run("bad", "thing")
    error = caught.value
    assert (error.code, error.message, error.hint, error.exit_code) == ("AUTH_REQUIRED", "Signed out", "Sign in", 77)
    assert isinstance(error.result, RunResult)
    assert OpenCLI().run("bad", "thing", check=False).exit_code == 77
    with pytest.raises(OpenCLIError, match="outcome is unknown") as caught:
        OpenCLI().run("slow", "thing", timeout=0.5)
    assert caught.value.code == "TIMEOUT"


def test_find_profile_skips_failures(fake: Fake) -> None:
    fake.profiles(TWO)
    found = OpenCLI().find_profile("owner", "ls", match=lambda rows: rows[0]["id"] == "bbb")
    assert found and found.name == "office"
    assert OpenCLI().find_profile("owner", "ls", match=lambda rows: False) is None


def test_remember_when_unknown_or_global(fake: Fake) -> None:
    fake.profiles(TWO)
    with pytest.raises(ProfileError, match="nobody"):
        OpenCLI().remember("nobody")
    OpenCLI().remember("home")
    assert fake.calls[-1] == ["profile", "use", "aaa"]


def test_setup_extension(fake: Fake, monkeypatch: pytest.MonkeyPatch) -> None:
    fake.profiles(TWO)
    assert len(OpenCLI().setup_extension()) == 2  # Already connected: no browser opens.
    fake.profiles([])
    opened = []
    monkeypatch.setattr(opencli, "chrome_profiles", lambda: [{"folder": "P1", "name": "Home", "extension": True}])
    monkeypatch.setattr(opencli, "open_store", opened.append)
    monkeypatch.setattr(opencli.time, "sleep", lambda _: fake.profiles(ONE) if opened else None)
    client = OpenCLI(notify=lambda _: None)
    assert [p.id for p in client.setup_extension()] == ["aaa"]
    with pytest.raises(ProfileError, match="chromewebstore"):
        client.setup_extension(chrome_profile="Work", timeout=0.01)
    assert opened == [None, "Work"]
    assert [p.id for p in client.setup_extension(chrome_profile="Home")] == ["aaa"]
    assert opened == [None, "Work"]  # Installed there already: nothing to wait for.


def test_advice_names_the_problem(fake: Fake, monkeypatch: pytest.MonkeyPatch) -> None:
    fake.profiles([])
    monkeypatch.setattr(opencli, "chrome_profiles", list)
    assert "setup-extension" in OpenCLI().advice()
    monkeypatch.setattr(opencli, "chrome_profiles", lambda: [{"name": "Work", "extension": True}])
    assert "installed in: Work" in OpenCLI().advice()


def test_stream_when_called_directly_then_streams_and_exit_code_pass_through(
    fake: Fake, capfd: pytest.CaptureFixture
) -> None:
    code = "from clitwy import opencli; import sys; from pathlib import Path\n"
    code += f"s = {str(fake.folder / 'fake.py')!r}\n"
    code += "opencli.find = lambda: opencli.Installation(Path(s), '2.2.0', (sys.executable, s))\n"
    code += "sys.exit(opencli.OpenCLI().stream(['echo', 'a b', '--', '-c']))"
    done = subprocess.run([sys.executable, "-c", code], input="in", capture_output=True, text=True, check=False)
    assert (done.returncode, done.stdout.strip()) == (7, "in|a b -- -c"), done.stderr


def test_cli_run_when_any_command_then_arguments_are_untouched(fake: Fake) -> None:
    args = ["github", "issue-create", "--allow-write", "-v", "--profile=x", "--", "--help"]
    assert CliRunner().invoke(app, ["opencli", "run", *args]).exit_code == 0
    assert fake.calls[-1] == args
    assert CliRunner().invoke(app, ["opencli", "run", "--profile", "aaa", "browser", "state"]).exit_code == 0
    assert fake.calls[-1] == ["--profile", "aaa", "browser", "state"]
    count = len(fake.calls)
    shown = CliRunner().invoke(app, ["opencli", "run", "--help"])
    assert shown.exit_code == 0 and "opencli" in shown.output
    assert len(fake.calls) == count


def test_cli_run_when_several_profiles_without_terminal_then_explain(fake: Fake) -> None:
    fake.profiles(TWO)
    result = CliRunner().invoke(app, ["opencli", "run", "site", "view"])
    assert "clitwy opencli run --profile home site" in result.output
    assert fake.calls[-1] == ["site", "view"]  # OpenCLI reports the error in its own format.


def test_ask_when_terminal_then_choose_and_remember(fake: Fake, monkeypatch: pytest.MonkeyPatch) -> None:
    fake.profiles(TWO)
    monkeypatch.setattr(commands, "sys", type("T", (), {"stdin": Tty(), "stderr": Tty()}))
    answers = iter([9, 2])
    monkeypatch.setattr(commands.typer, "prompt", lambda *a, **k: next(answers))
    monkeypatch.setattr(commands.typer, "confirm", lambda *a, **k: True)
    assert OpenCLI().stream(["site", "view"], ask=commands._ask) == 0
    assert fake.calls[-1] == ["--profile", "bbb", "site", "view"]
    assert OpenCLI().choose(["site", "view"]) == "bbb"


class Tty:
    def isatty(self) -> bool:
        return True


def test_cli_profiles_and_use(fake: Fake) -> None:
    fake.profiles(TWO)
    rows = json.loads(CliRunner().invoke(app, ["--json", "opencli", "profiles"]).stdout)
    assert [row["alias"] for row in rows] == ["home", "office", "old"]
    assert CliRunner().invoke(app, ["opencli", "use", "office", "--site", "github"]).exit_code == 0
    assert OpenCLI().choose(["github", "view"]) == "bbb"
    assert CliRunner().invoke(app, ["opencli", "use", "nobody"]).exit_code == 69


def package(root: Path, version: str) -> Path:
    script = root / opencli.MAIN
    script.parent.mkdir(parents=True)
    script.touch(mode=0o755)
    (script.parents[2] / "package.json").write_text(json.dumps({"name": opencli.PACKAGE, "version": version}))
    return script


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty machine: no OpenCLI, Bun or uv."""
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    monkeypatch.setenv("BUN_INSTALL", str(tmp_path / "bun"))
    monkeypatch.delenv("npm_config_prefix", raising=False)
    monkeypatch.setattr(opencli.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(opencli.sys, "executable", str(tmp_path / "venv/python"))
    monkeypatch.setattr(opencli, "_node", lambda: "node")
    monkeypatch.setattr(opencli, "probe", lambda *_: None)
    (tmp_path / "bin").mkdir()
    return tmp_path


def test_find_when_old_copy_shadows_then_newest_wins(machine: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert opencli.find() is None
    package(machine / "bin/node_modules", "2.1.0")
    newest = package(machine / "bun/install/global/node_modules", "2.10.0")
    assert opencli.find() == Installation(newest, "2.10.0", ("node", str(newest)))
    monkeypatch.setattr(opencli, "_node", lambda: None)
    with pytest.raises(OpenCLIError, match="Node.js"):
        opencli.find()
    monkeypatch.setattr(opencli, "find_bun", lambda: "/x/bun")
    assert opencli.find().command == ("/x/bun", str(newest))


@pytest.mark.parametrize("version", ["1.9.0", "3.0.0", "junk"])
def test_find_when_incompatible_then_not_used(machine: Path, version: str) -> None:
    package(machine / "bun/install/global/node_modules", version)
    assert opencli.find() is None


@pytest.mark.parametrize("has_uv", [True, False])
def test_install_when_nothing_present_then_bun_wheel_and_opencli(
    machine: Path, monkeypatch: pytest.MonkeyPatch, has_uv: bool
) -> None:
    ran = []
    real = opencli.shutil.which
    monkeypatch.setattr(
        opencli.shutil, "which", lambda n, path=None: "/x/uv" if n == "uv" and has_uv else real(n, path=path)
    )

    def run(argv: list[str], **_: object) -> RunResult:
        ran.append(argv)
        if argv[-1] == "bun-wheel":
            bun = machine / "bun/bin" / ("bun.exe" if os.name == "nt" else "bun")
            bun.parent.mkdir(parents=True)
            bun.touch(mode=0o755)
        else:
            package(machine / "bun/install/global/node_modules", "2.2.0")
        return RunResult(exit_code=0)

    monkeypatch.setattr(opencli.procs, "run", run)
    assert opencli.install(notify=lambda _: None).version == "2.2.0"
    assert ran[0][-3:] == (["tool", "install", "bun-wheel"] if has_uv else ["pip", "install", "bun-wheel"])
    assert ran[1][1:] == ["install", "--global", "@jackwener/opencli@2.1.0 - 2"]
    opencli.install(notify=lambda _: None)
    assert len(ran) == 2


def test_install_when_it_fails_then_show_the_command(machine: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(opencli, "find_bun", lambda: "/x/bun")
    monkeypatch.setattr(opencli.procs, "run", lambda *a, **k: RunResult(exit_code=1, stderr="offline"))
    with pytest.raises(OpenCLIError, match="offline") as caught:
        opencli.install(notify=lambda _: None)
    assert caught.value.code == "INSTALL_FAILED"
    quote = '"' if os.name == "nt" else "'"
    command = f"/x/bun install --global {quote}@jackwener/opencli@2.1.0 - 2{quote}"
    assert caught.value.hint == f"Try it yourself: {command}"
    with pytest.raises(OpenCLIError, match="not installed"):
        OpenCLI(auto_install=False).run("list")


def test_plugin_when_removed_from_opencli_then_explain_links(monkeypatch: pytest.MonkeyPatch) -> None:
    from clitwy.backends.opencli import runtime

    reply = RunResult(exit_code=2, data={"ok": False, "error": {"code": "unknown_command"}})
    monkeypatch.setattr(runtime, "invoke", lambda *a, **k: reply)
    result = CliRunner().invoke(app, ["opencli", "plugin", "ls"])
    assert result.exit_code == 78 and "~/.opencli/clis" in result.output


def test_adapter_test_uses_the_chosen_profile(fake: Fake) -> None:
    fake.profiles(TWO)
    assert OpenCLI("office").run("adapter", "test", "github/view").data["profile"] == "office"
    OpenCLI().remember("home", "github")
    assert OpenCLI().run("adapter", "test", "github/view").data["profile"] == "aaa"
    assert OpenCLI("office").run("adapter", "status").data["profile"] == "office"


@pytest.mark.parametrize("option", [["--profile", "office"], ["--profile=office"]])
def test_browser_when_profile_follows_subcommand_then_it_counts(
    fake: Fake, monkeypatch: pytest.MonkeyPatch, option: list[str]
) -> None:
    fake.profiles(TWO)
    monkeypatch.setenv("OPENCLI_PROFILE", "gone")
    args = ["browser", "open", "https://x.test", *option]
    assert OpenCLI().run(*args).data == {"profile": None, "args": args}
    # For a site it may be the adapter's own option, and after -- it is text.
    with pytest.raises(ProfileError):
        OpenCLI().run("site", "view", *option)
    with pytest.raises(ProfileError):
        OpenCLI().run("browser", "type", "--", *option)


def test_run_when_it_cannot_start_then_opencli_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    missing = str(tmp_path / "missing")
    monkeypatch.setattr(opencli, "find", lambda: Installation(Path(missing), "2.2.0", (missing,)))
    for call in (lambda: OpenCLI().run("list"), lambda: OpenCLI().stream(["list"])):
        with pytest.raises(OpenCLIError) as caught:
            call()
        assert caught.value.code == "START_FAILED"


def test_find_when_only_a_batch_launcher_then_not_used(machine: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(opencli.shutil, "which", lambda name, path=None: "C:/x/opencli.CMD")
    assert opencli.find() is None
    monkeypatch.setattr(opencli.shutil, "which", lambda name, path=None: "/x/opencli")
    assert opencli.find().command == ("/x/opencli",)


@pytest.mark.skipif(os.name != "posix", reason="POSIX signals")
@pytest.mark.parametrize("name", ["SIGTERM", "SIGHUP", "SIGINT"])
def test_stream_when_clitwy_is_stopped_then_command_stops_too(tmp_path: Path, name: str) -> None:
    child = tmp_path / "child.py"
    child.write_text(
        "import os, time; from pathlib import Path\n"
        f"Path({str(tmp_path / 'pid')!r}).write_text(str(os.getpid()))\ntime.sleep(30)"
    )
    code = "from clitwy import opencli; import sys; from pathlib import Path\n"
    code += f"s = {str(child)!r}\n"
    code += "opencli.find = lambda: opencli.Installation(Path(s), '2.2.0', (sys.executable, s))\n"
    code += "sys.exit(opencli.OpenCLI().stream(['list']))"
    number = getattr(signal, name)
    with subprocess.Popen([sys.executable, "-c", code], stderr=subprocess.DEVNULL, start_new_session=True) as parent:
        deadline = time.monotonic() + 15
        while not (tmp_path / "pid").exists() or not (tmp_path / "pid").read_text():
            assert time.monotonic() < deadline
            time.sleep(0.05)
        parent.send_signal(number)
        assert parent.wait(timeout=10) in (128 + number, 1)
    with pytest.raises(ProcessLookupError):
        os.kill(int((tmp_path / "pid").read_text()), 0)


def test_main_when_question_is_cancelled_then_130_and_windows_keeps_arguments(monkeypatch: pytest.MonkeyPatch) -> None:
    from clitwy import cli

    seen = []

    def app(args: list[str] | None, **_: object) -> int:
        seen.append(args)
        raise cli.typer.Abort

    monkeypatch.setattr(cli, "app", app)
    monkeypatch.setattr(sys, "argv", ["clitwy", "opencli", "run", "x", "*.toml"])
    assert cli.main() == 130
    monkeypatch.setattr(sys, "argv", ["clitwy", "info", "*"])
    cli.main()
    assert seen == [["opencli", "run", "x", "*.toml"], None]


@pytest.fixture
def batch_bun(monkeypatch: pytest.MonkeyPatch) -> OpenCLI:
    """OpenCLI on Windows, run by the bun.cmd that npm installs."""
    client = OpenCLI()
    client._found = opencli.Installation(Path("main.js"), "2.2.0", ("bun.CMD", "main.js"))
    monkeypatch.setattr(client, "choose", lambda *_: None)
    monkeypatch.setattr(opencli.subprocess, "Popen", lambda *_, **__: pytest.fail("started a batch file"))
    monkeypatch.setattr(opencli.procs.shutil, "which", lambda name, path=None: name)
    monkeypatch.setattr(opencli.procs.os, "name", "nt")
    return client


@pytest.mark.parametrize("how", ["run", "stream"])
def test_command_when_batch_file_would_interpret_argument_then_explained(batch_bun: OpenCLI, how: str) -> None:
    args = ["web", "read", "https://example.com/?a=1&calc"]
    with pytest.raises(OpenCLIError, match="Windows would interpret") as caught:
        batch_bun.run(*args) if how == "run" else batch_bun.stream(args)
    assert caught.value.code == "ARGUMENT_REFUSED" and "Node.js" in caught.value.hint


def test_install_when_bun_is_a_batch_file_then_range_is_accepted_and_refusal_keeps_hint(batch_bun: OpenCLI) -> None:
    argv = ["bun.CMD", "install", "--global", opencli.RELEASES]
    assert opencli.procs.startable(argv) == argv
    with pytest.raises(OpenCLIError, match="Windows would interpret") as caught:
        opencli._install(["bun.CMD", "a&b"], "OpenCLI", lambda _: None)
    assert caught.value.code == "INSTALL_FAILED" and caught.value.hint == "Try it yourself: bun.CMD a&b"
