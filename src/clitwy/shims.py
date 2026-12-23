# this_file: src/clitwy/shims.py
"""Render provider commands and retired console aliases for the selected installation."""

import hashlib
import os
import shlex
import sys
import tempfile
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from clitwy.core.fsutil import atomic, link_target
from clitwy.core.paths import home

ALIASES = {
    "mcxadmin-build-mcp": "clitwy.builders:mcp_main",
    "mcxadmin-build-openapi": "clitwy.builders:openapi_main",
    "mcxadmin-auth": "clitwy.cli:auth",
    "mcxadmin-oauth": "clitwy.mcp.login:main",
    "tw-groups": "clitwy.cli:provider_main",
    "tw-doctor": "clitwy.cli:provider_main",
}


def outfile(directory: Path, name: str) -> Path:
    return directory / (name + ".exe" if os.name == "nt" else name)


def identity(path: Path, source: Path | None = None) -> str | None:
    if path.is_symlink():
        return "link" if source and link_target(path) == str(source) else None
    if path.is_file() and path.stat().st_size < 8_000_000:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    return None


def render(name: str, action: str = "run") -> bytes:
    state = str(home())
    shim = name.startswith("mcx-") and action == "run"
    if name in ALIASES:
        module, func = ALIASES[name].split(":")
        code = f"import os,sys\nos.environ['CLITWY_HOME']={state!r}\nsys.argv[0]={name!r}\nfrom {module} import {func}\nsys.exit({func}())"
    elif os.name != "nt":
        command = shlex.join([sys.executable, "-m", "clitwy", action, name])
        flag = f"export _CLITWY_SHIM={shlex.quote(name)}\n" if shim else ""
        return f'#!/bin/sh\nexport CLITWY_HOME={shlex.quote(state)}\n{flag}exec {command} "$@"\n'.encode()
    else:
        code = f"import os,sys\nos.environ['CLITWY_HOME']={state!r}\nfrom clitwy.cli import main\nsys.exit(main([{action!r},{name!r},*sys.argv[1:]]))"
    if shim:
        code = f"import os\nos.environ['_CLITWY_SHIM']={name!r}\n" + code
    if os.name != "nt":
        return ("#!/bin/sh\nexec " + shlex.join([sys.executable, "-c", code]) + ' "$@"\n').encode()
    from distlib.scripts import ScriptMaker

    with tempfile.TemporaryDirectory() as tmp:
        source, out = Path(tmp) / "source", Path(tmp) / "built"
        source.mkdir()
        out.mkdir()
        filename = name + ".py"
        (source / filename).write_text(f"#!python\n{code}\n", encoding="utf-8")
        ScriptMaker(str(source), str(out)).make(filename)
        return (out / (name + ".exe")).read_bytes()


def _windows_parts(data: bytes) -> tuple[bytes, bytes]:
    # distlib appends a timestamped zip after its native launcher and shebang.
    with ZipFile(BytesIO(data)) as archive:
        script = archive.getinfo("__main__.py")
        return data[: script.header_offset], archive.read(script)


def current(path: Path, name: str, action: str = "run") -> bool:
    expected = render(name, action)
    if os.name != "nt":
        return path.read_bytes() == expected and os.access(path, os.X_OK)
    try:
        return _windows_parts(path.read_bytes()) == _windows_parts(expected)
    except (BadZipFile, KeyError):
        return False


def create(path: Path, data: bytes) -> str:
    """Hard-link the staged file so a concurrent user command always wins."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".mcx-") as tmp:
        stage = Path(tmp) / "launcher"
        stage.write_bytes(data)
        stage.chmod(0o755)
        os.link(stage, path)
    return hashlib.sha256(data).hexdigest()


def publish(
    directory: Path, commands: dict[str, str], *, remove: bool = False, dry_run: bool = False
) -> tuple[list[str], list[str]]:
    """Publish aliases and vendor executables without replacing unrelated commands."""
    from clitwy.core.registry import export_path, records, write

    ledger = export_path("shim")
    exports = records(ledger)
    receipts = exports.setdefault(str(directory), {})
    changes, conflicts = [], []
    for name, action in commands.items():
        dest = outfile(directory, name)
        previous = None
        if os.path.lexists(dest):
            if not receipts.get(name) or identity(dest) != receipts[name]:
                if not remove:
                    conflicts.append(name)
                continue
            if not remove and current(dest, name, action):
                continue
            previous = dest.read_bytes()
        elif remove and name not in receipts:
            continue
        changes.append(name)
        if dry_run:
            continue
        if remove:
            if previous is not None:
                dest.unlink()
            receipts.pop(name)
        elif previous is None:
            receipts[name] = create(dest, render(name, action))
        else:
            data = render(name, action)
            atomic(dest, data, 0o755)
            receipts[name] = hashlib.sha256(data).hexdigest()
        try:
            write(ledger, exports, sort_keys=True)
        except OSError:
            if not remove and identity(dest) == receipts[name]:
                dest.unlink()
            if previous is not None and not os.path.lexists(dest):
                create(dest, previous)
            raise
    return changes, conflicts
