# this_file: src/clitwy/notices.py
"""Keep migration advice off provider output and machine-readable stdout."""

import os
import sys
from functools import cache
from pathlib import Path

from clitwy.core.fsutil import atomic
from clitwy.core.paths import home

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


def pending(state: Path) -> bool:
    if (state / ".migrated-3").exists() or (state / ".created-3").exists():
        return False
    return (state / "credentials.json").is_file() or any(
        (state / "registry" / name).is_file()
        for name in ("baked.json", "openapi.json", "mcp-exports.json", "openapi-exports.json")
    )


def prompt() -> None:
    state = home()
    if not pending(state):
        return
    marker = state / ".migration-prompt"
    session = str(os.getppid()).encode()
    try:
        if (
            marker.is_file()
            and not marker.is_symlink()
            and marker.stat().st_size == len(session)
            and marker.read_bytes() == session
        ):
            return
        atomic(marker, session)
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
