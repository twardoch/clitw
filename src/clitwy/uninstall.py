# this_file: src/clitwy/uninstall.py
"""Remove an owned provider and remember its exclusion from the local installation."""

import argparse
import json
import sys

from .builders import _export, _intact, _records
from .mcp.config import legacy_aliases as mcp_aliases
from .mcp.install import commit, owned
from .names import resolve_provider
from .openapi._catalog import legacy_aliases as api_aliases
from .openapi.state import atomic
from .paths import install_lock, provider_path, registry_dir, uninstalled_names


def remove(selector: str) -> str:
    from .api import KINDS, integration

    directory = registry_dir()
    paths = {"openapi": directory / "openapi.json", "mcp": directory / "baked.json"}
    with install_lock():
        apis = _records(paths["openapi"])
        baked = _records(paths["mcp"])
        mcp = {name: row for name, row in baked.items() if isinstance(row, dict) and row.get("clitw_mcp")}
        blocked = uninstalled_names()
        presets = {name: kind for kind in KINDS for name in integration(kind).catalog()}
        aliases = {**api_aliases(), **mcp_aliases()}
        for name, row in [(n, r["clitw_mcp"]) for n, r in mcp.items()] + list(apis.items()):
            for key in ("legacy", "previous_name"):
                if alias := row.get(key):
                    aliases[alias] = name
        name = resolve_provider(selector, presets.keys() | mcp.keys() | apis.keys() | blocked, aliases)
        kind = "mcp" if name in mcp else "openapi" if name in apis else presets.get(name)
        if kind is None:
            # A previous run may still need to remove a recorded PATH export.
            kinds = KINDS
        else:
            kinds = (kind,)
        path = provider_path(name)
        if path.is_symlink() or (
            path.exists()
            and not (owned(name, mcp[name], path) if name in mcp else _intact(path, apis.get(name, {}), "openapi"))
        ):
            raise ValueError(f"{name}: existing executable has a different owner")
        if name not in blocked:
            atomic(directory / "uninstalled.json", (json.dumps(sorted(blocked | {name}), indent=2) + "\n").encode())
        if name in mcp or name in apis:
            entries = baked if name in mcp else apis
            commit(paths[kind], entries, {n: row for n, row in entries.items() if n != name}, {name: None})
    for kind in kinds:
        _export(kind, set(), None, only=name)
    return name


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="clitwy uninstall", description=__doc__)
    parser.add_argument("name", metavar="NAME", help="provider name shown by clitwy catalog or auth --list")
    args = parser.parse_args(argv)
    try:
        name = remove(args.name)
    except (OSError, TypeError, ValueError) as exc:
        print(f"Uninstall failed: {exc}", file=sys.stderr)
        return 1
    print(f"Uninstalled {name}")
    return 0
