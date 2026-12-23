# this_file: tests/test_procs.py
"""Run real local subprocesses against both vendor conventions."""

import json
import os
import sys
import time
from concurrent.futures import CancelledError, ThreadPoolExecutor
from threading import Event

import pytest

from clitwy.core import errors, procs
from clitwy.core.procs import run


@pytest.mark.parametrize(
    ("code", "error"),
    [
        (1, errors.ClitwyError),
        (2, errors.ClitwyError),
        (3, errors.ClitwyError),
        (4, errors.AuthRequired),
        (5, errors.ClitwyError),
        (7, errors.RateLimited),
        (10, errors.Unconfigured),
        (66, errors.NotInstalled),
        (69, errors.BridgeUnavailable),
        (75, errors.RateLimited),
        (77, errors.AuthRequired),
        (78, errors.Unconfigured),
        (130, errors.ClitwyError),
    ],
)
def test_run_when_provider_fails_then_maps_exit_and_masks_error(code, error):
    detail = {"error": "failed: sensitive", "code": "error", "hint": "retry"}
    stream = "sys.stderr"
    if code >= 66:
        detail = {"ok": False, "error": {"message": "failed: sensitive", "hint": "retry"}}
        stream = "sys.stdout"
    script = f"import sys; print({json.dumps(detail)!r}, file={stream}); sys.exit({code})"
    with pytest.raises(error) as exc:
        run([sys.executable, "-c", script], redact=["sensitive"])
    assert type(exc.value) is error
    result = exc.value.result
    assert result is not None and result.exit_code == code
    assert "sensitive" not in result.model_dump_json()
    assert "[REDACTED]" in (result.stdout if code >= 66 else result.stderr)
    assert "[REDACTED]" in json.dumps(result.data)
    message = str(exc.value)
    assert "sensitive" not in message and "failed" in message and "retry" in message and str(code) in message


def test_run_when_env_scoped_then_masks_json_and_keeps_parent(monkeypatch, tmp_path):
    monkeypatch.setenv("PARENT_ONLY", "hidden")
    token = 'sensitive"\n雪'
    script = """import os, json
assert 'PARENT_ONLY' not in os.environ
print(json.dumps(dict(ok=True, data=[os.environ['TOKEN'], os.getcwd()])))
"""
    result = run([sys.executable, "-c", script], cwd=tmp_path, env={"TOKEN": token}, redact=["", "sen", token])
    assert os.environ["PARENT_ONLY"] == "hidden"
    assert result.data == ["[REDACTED]", str(tmp_path.resolve())]
    assert json.loads(result.stdout)["data"] == result.data


def test_run_when_raw_or_unchecked_then_preserves_output():
    command = [sys.executable, "-c"]
    assert run([*command, "print('<post>hello</post>')"]).stdout == "<post>hello</post>" + os.linesep
    assert run([*command, "print('[1,2]')"]).data == [1, 2]
    script = """import sys; print('{"error":"denied"}', file=sys.stderr); sys.exit(4)"""
    result = run([*command, script], check=False)
    assert result.exit_code == 4 and result.data == {"error": "denied"}
    with pytest.raises(errors.ClitwyError, match="denied"):
        run([*command, """print('{"ok":false,"error":{"message":"denied"}}')"""])


def test_run_when_spawn_fails_or_timeout_then_stops(tmp_path):
    with pytest.raises(errors.PrereqMissing):
        run([str(tmp_path / "missing")])
    for timeout in (0, -1, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            run([sys.executable], timeout=timeout)
    with pytest.raises(TimeoutError):
        run([sys.executable, "-c", "import time; time.sleep(10)"], timeout=0.1)


def test_run_when_cancelled_then_reaps_process(tmp_path):
    cancel = Event()
    script = "import time,os,pathlib; pathlib.Path('pid').write_text(str(os.getpid())); time.sleep(10)"
    with ThreadPoolExecutor() as pool:
        future = pool.submit(run, [sys.executable, "-c", script], cwd=tmp_path, cancel=cancel, timeout=5)
        for _ in range(200):
            if (tmp_path / "pid").exists():
                break
            time.sleep(0.01)
        cancel.set()
        with pytest.raises(CancelledError):
            future.result(timeout=2)
    pid = int((tmp_path / "pid").read_text())
    if os.name == "posix":
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
    with pytest.raises(CancelledError):
        run(["never-spawn-this"], cancel=cancel)


def test_run_when_secret_is_numeric_or_embedded_in_log_then_masks_both_channels():
    secret = 'private"\n雪'
    script = f"import sys; print(786251); print('warn', {json.dumps(secret)!r}, file=sys.stderr)"
    result = run([sys.executable, "-c", script], redact=["786251", secret])
    assert result.data == "[REDACTED]"
    assert "private" not in result.stderr and "786251" not in result.stdout


def test_run_when_json_contains_duplicate_keys_then_raw_log_is_safe():
    script = """print('{"key":"sensitive","key":"public"}')"""
    result = run([sys.executable, "-c", script], redact=["sensitive"])
    assert "sensitive" not in result.stdout
    assert result.data == {"key": "public"}


@pytest.mark.parametrize("secret", ["false", "true", "ok", "data"])
def test_run_when_secret_matches_envelope_then_preserves_status_and_unwraps(secret):
    command = [sys.executable, "-c"]
    with pytest.raises(errors.ClitwyError, match="denied"):
        run([*command, """print('{"ok":false,"error":"denied"}')"""], redact=[secret])
    result = run([*command, """print('{"ok":true,"data":["allowed"]}')"""], redact=[secret])
    assert result.data == ["allowed"]


def test_run_when_secret_is_serialized_json_then_masks_it_even_inside_envelope():
    secret = '[{"handle":"demo","app_password":"sensitive"}]'
    for payload in (secret, json.dumps({"ok": True, "data": json.loads(secret)})):
        result = run([sys.executable, "-c", f"print({payload!r})"], redact=[secret])
        assert "sensitive" not in result.model_dump_json()
        assert result.data == "[REDACTED]"


def test_run_when_cancelled_then_stops_nested_installer(tmp_path):
    cancel = Event()
    installer = """
import pathlib, time
pathlib.Path("ready").touch()
time.sleep(0.6)
pathlib.Path("installed").touch()
"""
    wrapper = f"import sys; from clitwy.core.procs import run; run([sys.executable, '-c', {installer!r}])"
    with ThreadPoolExecutor() as pool:
        future = pool.submit(run, [sys.executable, "-c", wrapper], cwd=tmp_path, cancel=cancel, timeout=10)
        for _ in range(500):
            if (tmp_path / "ready").exists() or future.done():
                break
            time.sleep(0.01)
        cancel.set()
        with pytest.raises(CancelledError):
            future.result(timeout=3)
    assert (tmp_path / "ready").exists()
    time.sleep(0.7)
    assert not (tmp_path / "installed").exists()


def test_run_when_process_inspection_fails_then_still_stops_command(monkeypatch):
    import psutil

    def inaccessible(self, recursive):
        raise psutil.AccessDenied(self.pid)

    monkeypatch.setattr(psutil.Process, "children", inaccessible)
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        run([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.1)
    assert time.monotonic() - start < 3


@pytest.fixture
def windows(monkeypatch):
    launchers = {"npx": "tools/npx.CMD", "old": "tools/old.bat", "node": "tools/node.EXE"}
    monkeypatch.setattr(procs.os, "name", "nt")
    monkeypatch.setattr(procs.shutil, "which", lambda name, path: launchers.get(name) if path == "tools" else None)
    return {"PATH": "tools"}


@pytest.mark.parametrize("name", ["npx", "old"])
@pytest.mark.parametrize("character", list("&|<>^%\r\n"))
def test_startable_when_batch_file_and_shell_syntax_then_refused(windows, name, character):
    with pytest.raises(errors.ClitwyError, match="Windows"):
        procs.startable([name, "--url", f"a{character}b"], windows)


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["npx", "-y", "@scope/tool@1.0", 'a "b" (c)!'], "tools/npx.CMD"),
        (["old", "/a b"], "tools/old.bat"),
        (["node", "a&b%c"], "tools/node.EXE"),
        (["missing", "a&b"], "missing"),
    ],
)
def test_startable_when_windows_and_safe_then_only_resolves_the_name(windows, argv, expected):
    assert procs.startable(argv, windows) == [expected, *argv[1:]]


def test_replace_when_windows_then_waits_and_returns_exit_code(monkeypatch, capfd):
    monkeypatch.setattr(procs.os, "name", "nt")
    monkeypatch.setattr(procs.shutil, "which", lambda name, path: name)
    with pytest.raises(SystemExit) as exit_:
        procs.replace([sys.executable, "-c", "print('done'); raise SystemExit(7)"], dict(os.environ))
    assert exit_.value.code == 7
    assert capfd.readouterr().out.strip() == "done"
