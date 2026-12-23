# this_file: src/clitwy/core/procs.py
"""Bounded subprocess execution for OpenCLI, Slipway and plain commands."""

import json
import math
import os
import shlex
import shutil
import signal
import subprocess
import time
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import CancelledError
from contextlib import suppress
from pathlib import Path
from threading import Event

import psutil
from pydantic import JsonValue

from clitwy.core import errors
from clitwy.core.models import RunResult

_FAILURES = {
    4: errors.AuthRequired,
    7: errors.RateLimited,
    10: errors.Unconfigured,
    66: errors.NotInstalled,
    69: errors.BridgeUnavailable,
    75: errors.RateLimited,
    77: errors.AuthRequired,
    78: errors.Unconfigured,
}


def redactions(values: Iterable[str]) -> list[str]:
    """Include values escaped in JSON fragments embedded in diagnostic text."""
    originals = {value for value in values if value}
    variants = originals.copy()
    for ascii_only in (True, False):
        variants.update(json.dumps(value, ensure_ascii=ascii_only)[1:-1] for value in originals)
    return sorted(variants, key=len, reverse=True)


def mask(value: JsonValue, secrets: Sequence[str]) -> JsonValue:
    """Mask literal values after JSON decoding, including object keys."""
    if isinstance(value, (dict, list)):
        for secret in secrets:
            if secret.lstrip().startswith(("{", "[")):
                with suppress(ValueError):
                    if json.loads(secret) == value:
                        return "[REDACTED]"
    if isinstance(value, dict):
        return {mask(key, secrets): mask(item, secrets) for key, item in value.items()}
    if isinstance(value, list):
        return [mask(item, secrets) for item in value]
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, "[REDACTED]")
    elif secrets and json.dumps(value) in secrets:
        return "[REDACTED]"
    return value


def _decode(raw: bytes, secrets: Sequence[str]) -> tuple[str, JsonValue, bool]:
    """Inspect protocol fields on original JSON. Return only sanitized text and data."""
    text = raw.decode("utf-8", errors="replace")
    whole_secret = text.strip() in secrets
    try:
        payload = json.loads(text)
    except ValueError:
        return mask(text, secrets), None, False
    failed = isinstance(payload, dict) and payload.get("ok") is False
    masked = "[REDACTED]" if whole_secret else mask(payload, secrets)
    if payload != masked or any(secret in text for secret in secrets):
        text = json.dumps(masked, ensure_ascii=False)
    if isinstance(masked, dict) and payload.get("ok") is True and "data" in payload:
        masked = mask(payload["data"], secrets)
    return text, masked, failed


def _communicate(proc: subprocess.Popen, deadline: float, cancel: Event | None) -> tuple[bytes, bytes]:
    try:
        while True:
            if cancel is not None and cancel.is_set():
                raise CancelledError()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Command deadline exceeded")
            try:
                return proc.communicate(timeout=min(remaining, 0.1) if cancel is not None else remaining)
            except subprocess.TimeoutExpired:
                continue
    except BaseException:
        # Nested installers can start their own sessions. Snapshot before killing the wrapper.
        descendants: list[psutil.Process] = []
        with suppress(psutil.Error, OSError):
            descendants = psutil.Process(proc.pid).children(recursive=True)
        with suppress(ProcessLookupError):
            if os.name == "posix":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        for child in descendants:
            with suppress(psutil.Error, OSError):
                child.kill()
        raise


def startable(argv: Sequence[str], env: Mapping[str, str] | None = None) -> list[str]:
    """Find .cmd launchers such as npx on Windows, where starting a process by name only finds .exe files."""
    if os.name != "nt":
        return list(argv)
    binary = shutil.which(argv[0], path=(os.environ if env is None else env).get("PATH")) or argv[0]
    if binary.lower().endswith((".cmd", ".bat")) and any(set("&|<>^%\r\n") & set(arg) for arg in argv[1:]):
        raise errors.ClitwyError("Windows would interpret & | < > ^ % or a line break in an argument to this command")
    return [binary, *argv[1:]]


def shown(argv: Sequence[str]) -> str:
    """A command as the user would type it."""
    return subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)


def replace(argv: Sequence[str], env: Mapping[str, str]) -> None:
    """Become another command. On Windows exec returns to the caller at once, so wait and pass the exit code on."""
    if os.name == "nt":
        raise SystemExit(subprocess.run(startable(argv, env), env=env, check=False).returncode)
    os.execvpe(argv[0], argv, env)


def run(
    argv: Sequence[str],
    *,
    env: Mapping[str, str] | None = None,
    timeout: float = 30,
    redact: Iterable[str] = (),
    check: bool = True,
    cancel: Event | None = None,
    cwd: Path | None = None,
) -> RunResult:
    """Use the exact supplied environment. Pass the profile's redaction list separately."""
    if not argv or isinstance(argv, str) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Expected an argument list and a finite positive timeout")
    if cancel is not None and cancel.is_set():
        raise CancelledError()
    secrets = redactions(redact)
    deadline = time.monotonic() + timeout
    try:
        proc = subprocess.Popen(
            startable(argv, env),
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=os.name == "posix",
        )
    except OSError as exc:
        raise errors.PrereqMissing(f"Cannot start command: {exc.strerror}") from None
    with proc:
        out, err = _communicate(proc, deadline, cancel)
    stdout, data, failed = _decode(out, secrets)
    stderr, diagnostic, _ = _decode(err, secrets)
    if proc.returncode and isinstance(diagnostic, dict) and not failed:
        data = diagnostic
    result = RunResult(exit_code=proc.returncode, stdout=stdout, stderr=stderr, data=data)
    if check and (proc.returncode or failed):
        failure = _FAILURES.get(proc.returncode, errors.ClitwyError)
        error = failure(f"Command failed (exit {proc.returncode}): {(stdout if failed else stderr or stdout).strip()}")
        if proc.returncode:
            error.result = result
        raise error
    return result
