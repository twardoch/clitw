# this_file: src/clitwy/backends/opencli/plugins.py
"""Offline inventory of the Vexy OpenCLI plugin and per-command time limits.

The inventory lists the sites and commands of the pinned Vexy revision. It is
not part of the provider catalog: runtime discovery and live help still decide
what may run (see ``OpenCLIBackend.run_plugin``). ``scripts/importers/vexy.py``
regenerates ``catalog/plugins/vexy.json`` from a pinned checkout.
"""

import json
import re
from functools import cache
from importlib.resources import files

from clitwy.core.errors import Unconfigured
from clitwy.core.models import NAME

DEFAULT_TIMEOUT = 30.0
MAX_TIMEOUT = 3600.0
# Extra seconds beyond a command's own --timeout for start-up and output.
MARGIN = 30.0
# Commands that wait for the operator or a slow page without a --timeout argument.
WAITS = {
    ("vexy-wise", "statement-download"): 90.0,
    ("vexy-paypal", "statement-download"): 90.0,
    ("vexy-mellow", "invoices"): 60.0,
    ("vexy-mellow", "tasks"): 60.0,
    ("vexy-mellow", "invoice-pdf"): 90.0,
}


@cache
def vexy() -> dict:
    """The packaged Vexy inventory: provenance plus one record per command."""
    text = files("clitwy").joinpath("catalog/plugins/vexy.json").read_text(encoding="utf-8")
    return json.loads(text)


def vexy_commands(site: str | None = None) -> list[dict]:
    """Inventory rows, optionally for one exact site, sorted by site and command."""
    if site is not None and not re.fullmatch(NAME, site):
        raise Unconfigured("Invalid OpenCLI site")
    rows = [row for row in vexy()["commands"] if site is None or row["site"] == site]
    return sorted(rows, key=lambda row: (row["site"], row["name"]))


def vexy_sites() -> dict[str, list[str]]:
    """Each Vexy site with its command names."""
    sites: dict[str, list[str]] = {}
    for row in vexy_commands():
        sites.setdefault(row["site"], []).append(row["name"])
    return sites


def _timeout_argument(args: list[str]) -> float | None:
    for index, arg in enumerate(args):
        value = arg.split("=", 1)[1] if arg.startswith("--timeout=") else None
        if arg == "--timeout" and index + 1 < len(args):
            value = args[index + 1]
        if value is not None:
            try:
                return float(value)
            except ValueError:
                return None
    return None


def timeout(site: str, command: str, args: list[str]) -> float:
    """Seconds to allow one plugin call: its own --timeout plus a margin, or a known wait."""
    if (site, command) in WAITS:
        return WAITS[(site, command)]
    spec = next((row for row in vexy_commands() if row["site"] == site and row["name"] == command), None)
    declared = next(
        (arg for arg in (spec or {}).get("args", []) if arg["name"] == "timeout" and arg.get("type") == "int"),
        None,
    )
    if declared is None:
        return DEFAULT_TIMEOUT
    seconds = _timeout_argument(args)
    if seconds is None:
        seconds = float(declared.get("default") or 0)
    return min(MAX_TIMEOUT, max(DEFAULT_TIMEOUT, seconds + MARGIN))
