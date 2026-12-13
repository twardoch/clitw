# this_file: src/clitwy/health_legacy.py
"""Read the public binding of an older mcxadmin OpenAPI launcher without sourcing it."""

from __future__ import annotations

import os
import re
import shlex
from pathlib import Path

from .mcp.config import load
from .openapi.state import HEADER, STATIC, valid_url


def baked() -> dict:
    default = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "mcp2cli"
    path = Path(os.environ.get("MCP2CLI_CONFIG_DIR", default)) / "baked.json"
    return load(path) if path.is_file() else {}


def openapi(name: str, script: str, profiles: dict) -> dict | None:
    lines = script.rstrip().splitlines()
    if not lines:
        return None
    end = shlex.split(lines[-1])
    if len(end) == 7 and (end[0], end[2], end[4], end[6]) == ("exec", "--spec", "--base-url", "$@"):
        source, base = end[3], end[5]
        headers = _templates(script)
        # Match the wrapper destination to its baked profile if the older registry is available.
        profile = profiles.get(name)
        if profile and (base != profile.get("base_url") or source != profile.get("source")):
            return None
    elif (
        end[0] == "exec"
        and end[-2:] == ["@" + name, "$@"]
        and (len(end) == 4 or len(end) == 5 and Path(end[2]).name == "mcx_openapi_shared_refs.py")
    ):
        profile = profiles.get(name, {})
        if profile.get("source_type") != "spec" or profile.get("auth_headers") or profile.get("oauth"):
            return None
        source, base, headers = profile.get("source", ""), profile.get("base_url", ""), []
    else:
        return None
    spec = Path(source)
    if headers is None or not valid_url(base, base=True) or not spec.is_absolute() or not spec.is_file():
        return None
    return {"base_url": base, "source": source, "auth": ",".join(headers)}


def catalog_name(name: str, base: str, providers: dict) -> str | None:
    """Resolve legacy account variants only when the reviewed provider and base both match."""
    names = (
        [name]
        if name in providers
        else [canonical for canonical in providers if name.startswith(canonical.rsplit("-", 1)[0] + "-")]
    )
    matches = [
        canonical
        for canonical in names
        if base.rstrip("/") == (providers[canonical][0].base or providers[canonical][1].base).rstrip("/")
    ]
    return matches[0] if len(matches) == 1 else None


def _templates(script: str) -> list[str] | None:
    staged = {}
    refs = r"[A-Z_][A-Z_0-9]*"
    for var, template in re.findall(r'^  export (MCX_OPENAPI_AUTH_\d+)="(.+)"$', script, re.MULTILINE):
        names = re.findall(r"\$\{(" + refs + r")\}", template)
        style = template.partition(" ")[0]
        if len(names) == 1 and template == style + " ${" + names[0] + "}":
            staged[var] = style + " env:" + names[0]
        elif style == "Basic" and len(names) == 2 and template.startswith('Basic $(printf "%s:%s" '):
            staged[var] = f"Basic env:{names[0]}+env:{names[1]}"
        elif len(names) == 2 and template == style + " ${" + names[0] + "}:${" + names[1] + "}":
            staged[var] = f"{style} env:{names[0]}+env:{names[1]}"
        else:
            return None
    headers = []
    for line in script.splitlines():
        if not line.startswith("  set -- --auth-header "):
            continue
        _, _, _, header, *rest = shlex.split(line)
        field, value = header.split(":", 1)
        if value.startswith("env:MCX_OPENAPI_AUTH_"):
            header = field + ":" + staged.get(value.removeprefix("env:"), "")
        if rest != ["$@"] or not (HEADER.fullmatch(header) or STATIC.fullmatch(header)):
            return None
        headers.append(header)
    return headers
