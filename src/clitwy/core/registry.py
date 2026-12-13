# this_file: src/clitwy/core/registry.py
"""Read atomic snapshots and serialize registry mutations with the 2.x installation lock."""

import json
import os
from pathlib import Path

from filelock import FileLock

from .fsutil import atomic
from .paths import home, registry_dir


def pending(state: Path) -> bool:
    if (state / ".migrated-3").exists() or (state / ".created-3").exists():
        return False
    return (state / "credentials.json").is_file() or any(
        (state / "registry" / name).is_file()
        for name in ("baked.json", "openapi.json", "mcp-exports.json", "openapi-exports.json")
    )


def install_lock() -> FileLock:
    state = home()
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    # New installs share 2.x registry filenames. Mark them before the first write.
    marker = state / ".created-3"
    if not marker.exists() and not (state / ".migrated-3").exists() and not pending(state):
        atomic(marker, "3\n")
    return FileLock(state / "install.lock", timeout=180, is_singleton=True)


def binding_path(kind: str) -> Path:
    return registry_dir() / {"mcp": "baked.json", "openapi": "openapi.json"}[kind]


def export_path(kind: str) -> Path:
    return registry_dir() / f"{kind}-exports.json"


def _read(path: Path, default: dict | list) -> object:
    if path.is_symlink():
        raise ValueError(f"{path.name} registry is a symlink")
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return default


def records(path: Path) -> dict:
    data = _read(path, {})
    if not isinstance(data, dict):
        raise TypeError(f"invalid {path.name} registry")
    return data


def legacy_baked() -> dict:
    default = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "mcp2cli"
    return records(Path(os.environ.get("MCP2CLI_CONFIG_DIR", default)) / "baked.json")


def uninstalled_names() -> set[str]:
    names = _read(registry_dir() / "uninstalled.json", [])
    if not isinstance(names, list) or any(not isinstance(name, str) for name in names):
        raise ValueError("invalid uninstall registry")
    return set(names)


def write(path: Path, data: dict | list, *, sort_keys: bool = False) -> None:
    """Hold install_lock across the full read-modify-write operation at call sites."""
    with install_lock():
        if path.is_symlink():
            raise OSError(f"{path.name} registry is a symlink")
        atomic(path, json.dumps(data, sort_keys=sort_keys, indent=2) + "\n")


def save_uninstalled(names: set[str]) -> None:
    write(registry_dir() / "uninstalled.json", sorted(names))
