# this_file: src/clitwy/credentials.py
"""Set up credentials for installed, reviewed API bindings without contacting providers."""

from __future__ import annotations

import argparse
import getpass
import hashlib
import os
import re
import sys
import warnings
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values

from clitwy.core.registry import binding_path, records
from clitwy.names import UnknownProvider, resolve_provider
from clitwy.paths import home, provider_path, uninstalled_names


def saved_values() -> dict[str, str]:
    """Read the private credential store, rejecting links and overly broad POSIX permissions."""
    from clitwy.secrets.store import FileStore

    return FileStore(home() / "credentials.json").read()


def available_keys(file: Path | None = None) -> dict[str, str]:
    """Exported values override the selected dotenv, which overrides locally saved keys."""
    return {**saved_values(), **explicit_keys(file)}


def explicit_keys(file: Path | None = None) -> dict[str, str]:
    """Resolve process and dotenv overrides without consulting stored credentials."""
    if file is None and (selected := os.getenv("CLITWY_DOTENV") or os.getenv("CLITW_DOTENV")):
        file = Path(selected).expanduser()
    if file and not file.is_file():
        raise ValueError("The selected dotenv file does not exist.")
    explicit = {
        **(dotenv_values(file, interpolate=False) if file else {}),
        **{k: v for k, v in os.environ.items() if v},
    }

    def resolve(key: str, seen: set[str]) -> str:
        if key in seen or len(seen) >= 20:
            return ""
        return re.sub(r"\$\{([A-Za-z_][A-Za-z_0-9]*)\}", lambda m: resolve(m[1], seen | {key}), explicit.get(key) or "")

    return {key: resolved for key in explicit if (resolved := resolve(key, set()))}


def save_key(name: str, value: str) -> None:
    from clitwy.secrets.store import FileStore

    FileStore(home() / "credentials.json").update(name, value)


def reviewed_openapi(name: str, entry: dict) -> bool:
    from clitwy.openapi._catalog import providers

    pair = providers().get(name)
    if not pair or entry.get("preset") is not True or entry.get("customized"):
        return False
    tool = pair[0]
    return bool(
        tool.base and entry.get("base_url", "").rstrip("/") == tool.base.rstrip("/") and entry.get("auth") == tool.auth
    )


def binding_variables(auth: str) -> set[str]:
    from clitwy.openapi.state import HEADER

    result: set[str] = set()
    for header in auth.split(","):
        match = HEADER.fullmatch(header)
        if match and match[1].lower() != "user-agent":
            result.update(key for key in match.groups()[2:] if key)
    return result


def oauth_client_variables(name: str, preset: dict) -> dict[str, str]:
    """Only collect client credentials named by both the Google preset and its exact OAuth template."""
    google_endpoints = {
        "mcx-gmail": "https://gmailmcp.googleapis.com/mcp/v1",
        "mcx-google-drive": "https://drivemcp.googleapis.com/mcp/v1",
    }
    expected = google_endpoints.get(name.removesuffix("-mcpo"))
    if not expected or preset.get("url") != expected:
        return {}
    options = preset.get("oauth")
    if not isinstance(options, dict):
        return {}
    return {
        field: variable
        for field, variable in (("client_id", "GOOGLE_MCP_CLIENT_ID"), ("client_secret", "GOOGLE_MCP_CLIENT_SECRET"))
        if options.get(field) == f"${{env:{variable}}}"
    }


@lru_cache(maxsize=1)
def bundled_variables() -> set[str]:
    """Names reserved for the published provider endpoints in the user-wide dotenv."""
    from clitwy.mcp.config import auth_variables, presets
    from clitwy.openapi._catalog import providers

    names: set[str] = set()
    for tool, probe in providers().values():
        names.update(binding_variables(tool.auth), binding_variables(probe.auth))
    for name, preset in presets().items():
        names.update(auth_variables(preset))
        names.update(oauth_client_variables(name, preset).values())
    return names


def custom_mcp_value(name: str, conf: dict) -> str | None:
    """A user-pinned custom service may only implicitly load its own distinct dotenv variables."""
    value = os.getenv(name) or (conf.get("environment", {}).get("custom_vars") or {}).get(name)
    file = os.getenv("CLITWY_DOTENV") or os.getenv("CLITW_DOTENV")
    if not value and file and name not in bundled_variables():
        return dotenv_values(Path(file).expanduser(), interpolate=False).get(name)
    return value


def installed_keys() -> dict[str, set[str]]:
    from clitwy.mcp.config import auth_variables, presets
    from clitwy.mcp.install import owned
    from clitwy.openapi._catalog import providers
    from clitwy.openapi.state import registry

    result = {}
    removed = uninstalled_names()
    for name, entry in registry().items():
        if name in removed or not isinstance(entry, dict) or not reviewed_openapi(name, entry):
            continue
        launcher = provider_path(name)
        if launcher.is_symlink() or not launcher.is_file() or launcher.stat().st_size > 16384:
            continue
        if hashlib.sha256(launcher.read_bytes()).hexdigest() == entry.get("wrapper_sha256"):
            tool, probe = providers()[name]
            result[name] = binding_variables(tool.auth) | binding_variables(probe.auth)
    baked = binding_path("mcp")
    if baked.is_file():
        catalogue = presets()
        for name, entry in records(baked).items():
            if name in removed or not isinstance(entry, dict) or not isinstance(entry.get("clitw_mcp"), dict):
                continue
            preset = catalogue.get(name, {})
            meta = entry.get("clitw_mcp") or {}
            variables = set(oauth_client_variables(name, preset).values())
            if preset.get("auth_mode") == "key":
                variables.update(auth_variables(preset))
            if (
                preset
                and meta.get("config") == "catalog"
                and not meta.get("hold")
                and meta.get("mode") == "direct"
                and entry.get("source") == preset["url"]
                and provider_path(name).is_file()
                and owned(name, entry, provider_path(name))
            ):
                result.setdefault(name, set()).update(variables)
    return result


def cli_keys(argv: list[str], *, after_key: str | None = None) -> int:
    """List credential bindings or offer to save missing keys from a terminal."""
    parser = argparse.ArgumentParser(prog="clitwy auth keys", description=cli_keys.__doc__)
    parser.add_argument("names", nargs="*", metavar="NAME", help="restrict to named installed providers")
    parser.add_argument(
        "--list", action="store_true", help="show variable names and configuration status without prompting"
    )
    args = parser.parse_args(argv)
    try:
        installed = installed_keys()
        selected = set(installed)
        if args.names:
            from clitwy.mcp.config import legacy_aliases as mcp_aliases
            from clitwy.openapi._catalog import legacy_aliases as openapi_aliases

            aliases = {**mcp_aliases(), **openapi_aliases()}
            selected = set()
            for name in args.names:
                try:
                    selected.add(resolve_provider(name, installed, aliases))
                except UnknownProvider:
                    continue
        by_key = defaultdict(list)
        for name in selected:
            for key in installed[name]:
                if after_key is None or key > after_key:
                    by_key[key].append(name)
        if not by_key:
            print("No reviewed API-key bindings found for the selected installed providers.")
            return 0
        values = available_keys()
        interactive = not args.list and sys.stdin.isatty() and sys.stderr.isatty()
        for key, names in sorted(by_key.items()):
            configured = bool(values.get(key))
            print(f"{key}\t{'configured' if configured else 'missing'}\t{', '.join(sorted(names))}", flush=True)
            if not configured and interactive:
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    value = getpass.getpass(f"Save {key} locally (hidden; Enter skips): ")
                if value:
                    save_key(key, value)
                    print(f"Saved {key}.")
        return 0
    except (EOFError, KeyboardInterrupt):
        print("\nKey setup stopped.", file=sys.stderr)
        return 130
    except getpass.GetPassWarning:
        print("A terminal with hidden input is required to save a key.", file=sys.stderr)
        return 1
    except (ValueError, OSError) as exc:
        print(f"Key setup failed: {exc}", file=sys.stderr)
        return 1
