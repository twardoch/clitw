# this_file: src/clitwy/builders.py
"""Build independent mcx-NAME programs and publish them in a user-selected executable directory."""

from __future__ import annotations

import argparse
import base64
import hashlib
import math
import os
import re
import sys
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from clitwy.core.models import MCPInstall, Provider
from clitwy.core.paths import default_bin as _default_bin
from clitwy.core.registry import binding_path, export_path, records, write

from .openapi.state import NAME
from .paths import bin_dir, install_lock, provider_path
from .shims import create, current, render
from .shims import identity as _identity
from .shims import outfile as _outfile


@lru_cache(maxsize=1)
def _packaged_launchers() -> dict[str, tuple[Path, str]]:
    """Read installed console-script receipts once when the destination is already occupied."""
    try:
        dist = distribution("clitwy")
    except PackageNotFoundError:
        return {}
    names = {
        e.name for e in dist.entry_points if e.group == "console_scripts" and e.value == "clitwy.cli:provider_main"
    }
    return {
        Path(f.name).stem: (Path(f.locate()), f.hash.value)
        for f in dist.files or []
        if Path(f.name).stem in names and f.name.startswith("mcx-") and f.hash and f.hash.mode == "sha256"
    }


def _packaged(name: str, destination: Path) -> bool:
    receipt = _packaged_launchers().get(name)
    if not receipt or not destination.is_file():
        return False
    recorded, digest = receipt
    if not recorded.is_file() or recorded.is_symlink() or not destination.samefile(recorded):
        return False
    actual = base64.urlsafe_b64encode(hashlib.sha256(recorded.read_bytes()).digest()).decode().rstrip("=")
    return actual == digest


def _intact(source: Path, row: dict, kind: str) -> bool:
    metadata = row.get("clitw_mcp", {}) if kind == "mcp" else row
    return (
        not source.is_symlink()
        and source.is_file()
        and hashlib.sha256(source.read_bytes()).hexdigest() == metadata.get("wrapper_sha256")
    )


def migrate_exports(kind: str, renamed: dict[str, str]) -> None:
    """Move launcher exports previously created by this installation to their new provider names."""
    if _export(kind, set(), None, renamed):
        raise ValueError("one or more provider exports are occupied or modified")


def _export(
    kind: str,
    installed: set[str],
    directory: Path | None,
    renamed: dict[str, str] | None = None,
    *,
    only: str | None = None,
    quiet: bool = False,
    reconcile: bool = True,
) -> int:
    """Publish this run's successes; reconcile only recorded exports whose native binding disappeared."""
    ledger = export_path(kind)
    if not installed and not ledger.exists():
        return 0
    directory = directory.expanduser().resolve() if directory is not None else None
    errors = 0
    with install_lock():
        path = binding_path(kind)
        registry = records(path)
        previous = records(ledger)
        exports = {k: dict(v) for k, v in previous.items()}
        undo = []
        targets = {(directory, n) for n in installed if directory is not None}
        renamed = dict(renamed or {})
        for canonical, entry in registry.items():
            meta = entry.get("clitw_mcp", {}) if kind == "mcp" else entry
            if old := meta.get("previous_name"):
                renamed.setdefault(old, canonical)
        try:
            for folder, entries in list(exports.items()) if reconcile else ():
                for name, identity in list(entries.items()):
                    if only is not None and name != only:
                        continue
                    if not (
                        NAME.fullmatch(name)
                        and Path(folder).is_absolute()
                        and isinstance(identity, str)
                        and (identity == "link" or re.fullmatch(r"[a-f0-9]{64}", identity))
                    ):
                        raise ValueError("invalid export receipt")
                    entry = registry.get(name)
                    source, dest = provider_path(name), _outfile(Path(folder), name)
                    if (
                        source.exists()
                        and entry is not None
                        and (kind != "mcp" or entry.get("clitw_mcp", {}).get("mode") != "held")
                    ):
                        continue
                    if (
                        only is None
                        and (new_name := renamed.get(name))
                        and new_name in registry
                        and new_name != name
                        and (kind != "mcp" or registry[new_name].get("clitw_mcp", {}).get("mode") != "held")
                    ):
                        if not NAME.fullmatch(new_name):
                            raise ValueError("invalid renamed provider")
                        if not _intact(provider_path(new_name), registry[new_name], kind):
                            print(f"{new_name}: private wrapper changed before export", file=sys.stderr)
                            errors += 1
                            continue
                        new_path = _outfile(Path(folder), new_name)
                        if os.path.lexists(new_path) and not (
                            (
                                entries.get(new_name)
                                and _identity(new_path, provider_path(new_name)) == entries[new_name]
                            )
                            or _packaged(new_name, new_path)
                        ):
                            print(f"{new_name}: existing PATH command retained", file=sys.stderr)
                            errors += 1
                            continue
                        if Path(folder).is_dir():
                            targets.add((Path(folder), new_name))
                    if _identity(dest, source) == identity:
                        data = None if dest.is_symlink() else dest.read_bytes()
                        dest.unlink()
                        undo.append(("removed", dest, source, identity, data))
                    del entries[name]
                if not entries:
                    del exports[folder]
            for folder_path, name in sorted(targets):
                source, dest = provider_path(name), _outfile(folder_path, name)
                entry = registry.get(name, {})
                if not _intact(source, entry, kind):
                    print(f"{name}: private wrapper changed before export", file=sys.stderr)
                    errors += 1
                    continue
                if os.name != "nt" and folder_path == bin_dir().resolve():
                    continue
                known = exports.get(str(folder_path), {}).get(name)
                if os.path.lexists(dest):
                    if known and _identity(dest, source) == known:
                        if known != "link" and current(dest, name):
                            continue
                        data = None if dest.is_symlink() else dest.read_bytes()
                        dest.unlink()
                        undo.append(("removed", dest, source, known, data))
                    else:
                        print(f"{name}: PATH destination is occupied; existing file retained", file=sys.stderr)
                        errors += 1
                        continue
                identity = create(dest, render(name))
                undo.append(("created", dest, source, identity, None))
                exports.setdefault(str(folder_path), {})[name] = identity
            if exports != previous:
                write(ledger, exports, sort_keys=True)
        except (ValueError, OSError):
            for action, dest, source, identity, data in reversed(undo):
                if action == "created" and _identity(dest, source) == identity:
                    dest.unlink()
                elif action == "removed" and not os.path.lexists(dest):
                    dest.symlink_to(source) if data is None else create(dest, data)
            raise
    count = len(installed) - errors
    if count > 0 and directory is not None and not quiet:
        print(f"{count} mcx command(s) available in {directory}")
    return int(bool(errors))


def _run(kind: str, argv: list[str] | None, *, probe: bool = True) -> int:
    argv = sys.argv[1:] if argv is None else argv
    options = argparse.ArgumentParser(add_help=False, allow_abbrev=not probe)
    options.add_argument(
        "--bin-dir", type=Path, default=_default_bin(), help="directory for generated mcx-NAME executables"
    )
    if kind == "mcp" and probe:
        options.add_argument("--jobs", type=int, default=6, help="maximum concurrent schema checks")
        options.add_argument("--timeout", type=float, default=18, help="seconds per MCP schema check")
    args, _ = options.parse_known_args(argv)
    parser = argparse.ArgumentParser(
        prog="mcxadmin-build-" + kind if probe else "clitwy mcp install",
        parents=[options],
        allow_abbrev=not probe,
        description=__doc__ if probe else "Install MCP wrappers and export their commands.",
    )
    installed = set()
    if kind == "mcp":
        from .build_discovery import discover
        from .mcp import cli_install

        if probe and (not 1 <= args.jobs <= 32 or not math.isfinite(args.timeout) or args.timeout <= 0):
            parser.error("use 1–32 jobs and a positive finite timeout")
        result = cli_install(
            argv,
            parser=parser,
            installed=installed,
            discover=(lambda s, c, r: discover(s, c, r, args.jobs, args.timeout)) if probe else None,
            export_migrated=probe,
        )
    else:
        from .openapi.install import main

        result = main(argv, parser=parser, installed=installed)
    try:
        return max(result, _export(kind, installed, args.bin_dir))
    except (OSError, ValueError, TypeError) as exc:
        print(
            f"Could not export {kind} executables ({type(exc).__name__}): check the destination and registry",
            file=sys.stderr,
        )
        return 1


def mcp_main(argv: list[str] | None = None) -> int:
    """Console entry point for mcxadmin-build-mcp."""
    from clitwy.notices import aliases

    aliases()
    return _run("mcp", argv)


def mcp_install_main(argv: list[str]) -> int:
    """Install and export MCP wrappers without contacting the servers."""
    return _run("mcp", argv, probe=False)


def openapi_main(argv: list[str] | None = None) -> int:
    """Console entry point for mcxadmin-build-openapi."""
    from clitwy.notices import aliases

    aliases()
    return _run("openapi", argv)


def openapi_install_main(argv: list[str]) -> int:
    """Preserve the 2.x parser and publish only successful installs."""
    from .openapi.install import main

    installed: set[str] = set()
    result = main(argv, installed=installed)
    return max(result, _export("openapi", installed, _default_bin(), quiet=True))


def sync_shims(provider: Provider, action: str) -> None:
    """Publish provider launchers after a successful managed install."""
    local_mcp = isinstance(provider.install, MCPInstall) and provider.install.command
    if provider.backend in ("mcp", "openapi") and not local_mcp:
        if action != "uninstall" and _export(
            provider.backend, set(provider.launchers or [provider.name]), _default_bin(), quiet=True
        ):
            raise ValueError("Provider installed but launcher export failed")
        return
    # Native package managers own CLI-Anything and local command locations.
    if not provider.launchers or provider.backend in ("clianything", "local"):
        return
    from .core.models import NAME as command_name
    from .shims import publish

    if any(not re.fullmatch(command_name, n) for n in provider.launchers):
        raise ValueError("Invalid launcher")
    commands = {n: "serve" if n.endswith("-mcp") or "cli" not in provider.kind else "run" for n in provider.launchers}
    with install_lock():
        if provider.backend == "navidm" and action != "uninstall":
            from .backends.navidm.install import receipt

            if receipt(provider).get("mode") in ("global", "uv"):
                return
        _, conflicts = publish(_default_bin().expanduser().resolve(), commands, remove=action == "uninstall")
        if conflicts:
            raise ValueError(f"Existing PATH commands retained: {', '.join(conflicts)}")
