# this_file: src/clitwy/runtimes/uv.py
"""Run uv tool operations without a shell, respecting uv's environment overrides."""

import re
import shutil

from clitwy.core import procs
from clitwy.core.errors import ClitwyError, PrereqMissing
from clitwy.core.models import RunResult

from . import probe


def detect() -> str | None:
    return probe("uv", "--version")


def _tool(*args: str, check: bool = True) -> RunResult:
    binary = shutil.which("uv")
    if not binary:
        raise PrereqMissing("Install uv to manage Python tools")
    return procs.run([binary, "tool", *args], check=check, timeout=300)


def _change(action: str, package: str) -> RunResult:
    if not package.strip() or package.startswith("-"):
        raise ValueError("Expected one package, not a uv option")
    return _tool(action, package)


def install(package: str) -> RunResult:
    return _change("install", package)


def upgrade(package: str) -> RunResult:
    return _change("upgrade", package)


def uninstall(package: str) -> RunResult:
    return _change("uninstall", package)


def list_tools() -> dict[str, str]:
    """Map installed distributions to versions, excluding their command names."""
    result = _tool("list", "--json", check=False)
    if result.exit_code == 0:
        if not isinstance(result.data, list):
            raise ClitwyError("Expected an array from uv tool list --json")
        tools = {}
        for row in result.data:
            match row:
                case {"name": str(name), "version": str(version)}:
                    tools[name] = version
                case _:
                    raise ClitwyError("Invalid uv tool list entry")
        return tools
    if "unexpected argument '--json'" not in result.stderr:
        raise ClitwyError(result.stderr or "uv tool list failed")
    # uv 0.13.9 only prints package headers followed by executable bullets.
    tools = {}
    for line in _tool("list", "--color", "never").stdout.splitlines():
        if line.startswith("- ") or not line.strip():
            continue
        match = re.fullmatch(r"([\w.-]+) v(\S+)(?: .*)?", line)
        if not match:
            raise ClitwyError("Unexpected uv tool list output")
        tools[match[1]] = match[2]
    return tools
