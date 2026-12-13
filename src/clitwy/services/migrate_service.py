# this_file: src/clitwy/services/migrate_service.py
"""Inventory installed 2.x bindings offline, then restore their public launchers."""

import os
import shutil
from contextlib import nullcontext
from pathlib import Path

from clitwy.builders import _export, _intact
from clitwy.core.fsutil import atomic
from clitwy.core.paths import default_bin, home, registry_dir
from clitwy.core.registry import binding_path, export_path, install_lock, records, uninstalled_names
from clitwy.health import path_commands
from clitwy.notices import legacy_env
from clitwy.openapi.state import NAME
from clitwy.paths import provider_path
from clitwy.shims import ALIASES, current, identity, outfile, publish


def _console_script(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            body = stream.read(16384)
    except OSError:
        return False
    if b"sys.exit(" not in body or b"sys.argv[0]=" in body:
        return False
    return any(
        f"from {mod} import {func}".encode() in body for mod, func in (v.split(":") for v in set(ALIASES.values()))
    )


def detect() -> dict:
    """Only inspect file presence and launcher names. Never read credentials."""
    paths = path_commands()
    paths.update({name: Path(path) for name in ALIASES if (path := shutil.which(name))})
    return {
        "legacy_env": legacy_env(),
        "registry": registry_dir().is_dir(),
        "baked": binding_path("mcp").is_file(),
        "credentials": (home() / "credentials.json").is_file(),
        "openapi": binding_path("openapi").is_file(),
        "exports": [kind for kind in ("openapi", "mcp") if export_path(kind).is_file()],
        "path": sorted(paths),
        "console_scripts": sorted(name for name, path in paths.items() if path.is_file() and _console_script(path)),
    }


def _exports(kind: str) -> dict:
    try:
        exports = records(export_path(kind))
    except (TypeError, ValueError):
        raise ValueError(f"Invalid {kind} export registry") from None
    for folder, entries in exports.items():
        if (
            not Path(folder).is_absolute()
            or not isinstance(entries, dict)
            or not all(isinstance(value, str) for value in entries.values())
        ):
            raise ValueError(f"Invalid {kind} export receipt")
    return exports


def _providers(kind: str, directory: Path) -> tuple[dict[Path, set[str]], list[str]]:
    """Plan all exports before any launcher is published."""
    try:
        bindings = records(binding_path(kind))
    except (TypeError, ValueError):
        raise ValueError(f"Invalid {kind} registry") from None
    exports = _exports(kind)
    targets: dict[Path, set[str]] = {directory: set()}
    blocked = uninstalled_names()
    for folder, entries in exports.items():
        targets.setdefault(Path(folder), set()).update(entries)
    if any(not isinstance(row, dict) or not isinstance(row.get("clitw_mcp", {}), dict) for row in bindings.values()):
        raise ValueError(f"Invalid {kind} registry entry")
    for name, row in bindings.items():
        if kind == "mcp" and not row.get("clitw_mcp"):
            continue
        targets[directory].add(name)
    planned = {}
    conflicts: list[str] = []
    for folder, names in targets.items():
        selected = set()
        for name in sorted(names):
            if not NAME.fullmatch(name):
                raise ValueError("Invalid installed provider name")
            row = bindings.get(name, {})
            if name in blocked or row.get("clitw_mcp", {}).get("mode") == "held":
                continue
            source, dest = provider_path(name), outfile(folder, name)
            known = exports.get(str(folder), {}).get(name)
            if not _intact(source, row, kind):
                conflicts.append(name)
                continue
            if dest == source:
                continue
            if os.path.lexists(dest):
                if not known or identity(dest, source) != known:
                    conflicts.append(name)
                    continue
                if known != "link" and current(dest, name):
                    continue
            selected.add(name)
        if selected:
            planned[folder] = selected
    return planned, conflicts


def migrate(directory: Path | None = None, *, dry_run: bool = False, auto: bool = False, confirm: bool = False) -> dict:
    if auto and confirm:
        raise ValueError("Cannot combine --auto with --confirm.")
    directory = (directory or default_bin()).expanduser().resolve()
    state = detect()
    with nullcontext() if dry_run else install_lock():
        _exports("shim")
        plans = {kind: _providers(kind, directory) for kind in ("mcp", "openapi")}
        imported: list[str] = []
        retained: list[str] = []
        if confirm and state["credentials"]:
            from clitwy.migrate.credentials import import_credentials

            imported, retained = import_credentials(dry_run=dry_run)
        changes, conflicts = publish(directory, dict.fromkeys(ALIASES, "alias"), dry_run=dry_run)
        for kind, (planned, blocked) in plans.items():
            conflicts.extend(blocked)
            for folder, selected in planned.items():
                if not dry_run and _export(kind, selected, folder, quiet=True, reconcile=False):
                    conflicts.extend(selected)
                else:
                    changes.extend(selected)
        marker = home() / ".migrated-3"
        if not dry_run and not conflicts and not retained and not os.path.lexists(marker):
            atomic(marker, "3\n")
    return {
        "state": state,
        "dry_run": dry_run,
        "changes": sorted(set(changes)),
        "conflicts": sorted(set(conflicts)),
        "imported": imported,
        "credential_conflicts": retained,
    }
