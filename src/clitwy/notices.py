# this_file: src/clitwy/notices.py
"""Keep migration advice off provider output and machine-readable stdout."""

import os
import sys
from contextlib import suppress
from functools import cache
from pathlib import Path

from clitwy.core.fsutil import atomic
from clitwy.core.paths import home
from clitwy.core.registry import pending

_ENV = ("CLITW_HOME", "CLITW_DOTENV", "CLITW_MCP_NONINTERACTIVE", "CLITW_MCPROXY_DIR")
_COMMANDS = {
    "mcxadmin-build-mcp": "mcp install",
    "mcxadmin-build-openapi": "openapi install",
    "mcxadmin-auth": "auth",
    "mcxadmin-oauth": "mcp login",
    "tw-groups": "groups",
    "tw-doctor": "doctor",
}


def legacy_env() -> list[str]:
    return [name for name in _ENV if name in os.environ]


@cache
def deprecated(name: str, replacement: str) -> None:
    print(f"{name} is deprecated and will be removed in 3.1. Use {replacement}.", file=sys.stderr)


def aliases() -> None:
    name = Path(sys.argv[0]).stem
    if name in _COMMANDS:
        deprecated(name, f"clitwy {_COMMANDS[name]}")
    if variables := legacy_env():
        deprecated(", ".join(variables), "the CLITWY_ prefix")


def _shell() -> int:
    """The parent shell. On Windows, console scripts and venvs start Python through a new launcher process each time."""
    parent = os.getppid()
    if os.name == "nt":
        import psutil

        launchers = {os.path.normcase(os.path.abspath(p)) for p in (sys.executable, sys.argv[0], sys.argv[0] + ".exe")}
        with suppress(psutil.Error):
            process = psutil.Process(parent)
            while process and os.path.normcase(process.exe()) in launchers:
                process = process.parent()
            if process:
                return process.pid
    return parent


def prompt(selected: Path | None = None) -> None:
    state = selected.expanduser().resolve() if selected else home()
    if not pending(state):
        return
    marker = state / ".migration-prompt"
    session = str(_shell()).encode()
    try:
        # Remember recent parent shells even when two terminals alternate.
        previous = (
            marker.read_bytes().split()
            if marker.is_file() and not marker.is_symlink() and marker.stat().st_size <= 4096
            else []
        )
        if session in previous:
            return
        atomic(marker, b" ".join([*previous[-127:], session]))
    except OSError:
        pass
    print("Found clitwy 2.x state. Run clitwy migrate to restore your commands.", file=sys.stderr)


def auto_migrate(name: str) -> None:
    from clitwy.paths import provider_path
    from clitwy.services.migrate_service import migrate

    if not provider_path(name).exists() or pending(home()):
        report = migrate(auto=True)
        for conflict in report["conflicts"]:
            print(f"{conflict}: occupied or modified, retained", file=sys.stderr)
