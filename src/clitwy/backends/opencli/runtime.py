# this_file: src/clitwy/backends/opencli/runtime.py
"""OpenCLI npm ownership, transport and runtime discovery."""

import os
import re
import socket
import time
import tomllib
import webbrowser
from importlib.resources import files
from pathlib import Path

from clitwy import opencli
from clitwy.core import procs
from clitwy.core.errors import BridgeUnavailable, ClitwyError, NotInstalled, Unconfigured
from clitwy.core.models import NAME, Provider, RunResult
from clitwy.core.registry import install_lock, records, registry_dir, write
from clitwy.runtimes import node, probe

PIN = tomllib.loads(files("clitwy").joinpath("catalog/pins.toml").read_text())["opencli"]
STORE = opencli.STORE
MAX_LIST_PAGES = 100


def entry(prefix: str) -> Path:
    base = Path(prefix) if os.name == "nt" else Path(prefix) / "lib"
    return base / "node_modules/@jackwener/opencli/dist/src/main.js"


def valid_receipt(row: dict) -> bool:
    return (
        isinstance(row, dict)
        and isinstance(row.get("managed"), bool)
        and isinstance(row.get("version"), str)
        and bool(row["version"])
        and isinstance(row.get("prefix"), str)
        and Path(row["prefix"]).is_absolute()
        and "\x00" not in row["prefix"]
    )


def command() -> list[str]:
    """Run the npm copy, or a newer compatible one such as a Bun installation."""
    prefix = probe("npm", "prefix", "-g")
    owned = entry(prefix) if prefix and entry(prefix).is_file() else None
    found = opencli.find()
    if found and not opencli.version_of(found.path):
        found = None  # A launcher of unknown origin is not enough for the checked inventory.
    if owned and (not found or opencli.newer_or_equal(opencli.version_of(owned) or PIN["version"], found.version)):
        return ["node", str(owned)]
    if found:
        return list(found.command)
    raise NotInstalled("OpenCLI is not installed. Run: clitwy opencli setup")


def invoke(args: list[str], **kwargs) -> RunResult:
    # Discovery loads plugins too, even when no profile was selected.
    env = kwargs.get("env") or os.environ
    sensitive = [env[key] for key in ("VEXY_INVOICE_URL", "VEXY_SALDEO_PRIVATE") if key in env]
    if sensitive:
        kwargs["redact"] = [*kwargs.get("redact", ()), *sensitive]
    try:
        return procs.run([*command(), *args], **kwargs)
    except BridgeUnavailable as exc:
        error = BridgeUnavailable("OpenCLI browser bridge unavailable. Run opencli doctor.")
        error.result = exc.result
        raise error from exc


def change(provider: Provider, action: str) -> None:
    prefix = node.require("opencli").details["prefix"]
    if not prefix:
        raise Unconfigured("Cannot determine npm prefix")
    with install_lock():
        path = registry_dir() / "opencli.json"
        rows = records(path)
        if not all(valid_receipt(row) for row in rows.values()):
            raise Unconfigured("Invalid OpenCLI registry")
        if action != "install" and provider.id not in rows:
            raise NotInstalled(provider.id)
        if provider.id in rows and rows[provider.id]["prefix"] != prefix:
            raise Unconfigured("npm prefix changed")
        shared = [row for row in rows.values() if row["prefix"] == prefix]
        version = probe("node", str(entry(prefix)), "--version") if entry(prefix).is_file() else None
        managed = shared[0]["managed"] if shared else not entry(prefix).exists()
        if action == "uninstall":
            receipt = rows.pop(provider.id)
            if managed and len(shared) == 1 and version and version == receipt["version"]:
                procs.run(["npm", "uninstall", "-g", PIN["npm"]], timeout=180)
        else:
            if not managed and version != PIN["version"]:
                raise Unconfigured("Existing npm OpenCLI does not match the pin")
            if managed and (action == "upgrade" or version != PIN["version"]):
                procs.run(["npm", "i", "-g", f"{PIN['npm']}@{PIN['version']}"], timeout=180)
                if probe("node", str(entry(prefix)), "--version") != PIN["version"]:
                    raise Unconfigured("OpenCLI version mismatch")
            rows[provider.id] = {"prefix": prefix, "version": PIN["version"], "managed": managed}
        write(path, rows)


def unknown_option(result: RunResult, flag: str) -> bool:
    data = result.data
    error = data.get("error", {}) if isinstance(data, dict) else {}
    if isinstance(error, dict) and error.get("code") == "commander.unknownOption" and flag in error.get("message", ""):
        return True
    if result.exit_code or error:
        raise ClitwyError("OpenCLI discovery failed")
    return False


def doctor() -> dict:
    report = invoke(["doctor", "-f", "json"], check=False)
    if unknown_option(report, "-f"):
        report = invoke(["doctor"])
    if not isinstance(report.data, dict):
        raise ClitwyError("Invalid OpenCLI doctor report")
    return report.data


def setup_extension(timeout: float = 120) -> dict:
    deadline = time.monotonic() + timeout
    opened = False
    while time.monotonic() < deadline:
        report = doctor()
        # With several profiles connected, only their own entries say so.
        states = [report, *(p for p in report.get("profiles") or [] if isinstance(p, dict))]
        if any(state.get("extensionConnected") is True for state in states):
            return report
        if not opened:
            webbrowser.open(STORE)
            opened = True
        time.sleep(2)
    raise BridgeUnavailable(f"Install the extension at {STORE} or set OPENCLI_CDP_ENDPOINT for headless use")


def port_owner(running: bool) -> str:
    if running:
        return "opencli"
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 19825))
        except OSError:
            return "occupied"
    return "free"


def adapters(site: str | None = None) -> list[dict]:
    if site is not None:
        return _listed_adapters(["--site", site])
    result = invoke(["list", "--catalog", "-f", "json"], check=False)
    if not unknown_option(result, "--catalog"):
        if not isinstance(result.data, list):
            raise ClitwyError("Invalid OpenCLI catalog")
        return [
            r
            for r in result.data
            if isinstance(r, dict) and isinstance(r.get("site"), str) and isinstance(r.get("name"), str)
        ]
    return _listed_adapters([])


def _listed_adapters(filters: list[str]) -> list[dict]:
    rows = []
    offset = 0
    for _ in range(MAX_LIST_PAGES):
        page = invoke(["list", *filters, "--limit", "100", "--offset", str(offset), "-f", "json"]).data
        if not isinstance(page, dict) or not isinstance(page.get("commands"), list):
            raise ClitwyError("Invalid OpenCLI list")
        for item in page["commands"]:
            if not isinstance(item, dict) or not isinstance(item.get("command"), str):
                continue
            site, _, name = item["command"].partition(" ")
            if name and "access" in item:
                rows.append(dict(item, site=site, name=name))
        if "nextOffset" not in page:
            return rows
        next_offset = page["nextOffset"]
        if type(next_offset) is not int or next_offset <= offset:
            raise ClitwyError("Invalid OpenCLI list offset")
        offset = next_offset
    raise ClitwyError("OpenCLI list exceeded the page limit")


def additions(sites: list[Provider], plugins: list[str]) -> list[dict]:
    known = {(p.install.site, c["name"]) for p in sites for c in p.install.commands}
    extra = []
    for row in adapters():
        site, name = row["site"], row["name"]
        if row.get("origin") in {"plugin", "user"} or (site, name) not in known:
            origin = row.get("origin") or ("plugin" if site in plugins else "user")
            extra.append(dict(row, origin=origin))
    return extra


def plugin_commands(site: str, rows: list, known: set[str]) -> list[dict]:
    """OpenCLI 2.1 omits origin. Restrict its results to commands absent from the pinned manifest."""
    commands = []
    for row in rows:
        if not isinstance(row, dict) or row.get("origin", "user") not in ("plugin", "user"):
            continue
        label = row.get("command")
        if not isinstance(label, str) or not label.startswith(f"{site} "):
            continue
        name = label.removeprefix(f"{site} ")
        if name not in known and re.fullmatch(NAME, name) and row.get("access") in ("read", "write"):
            commands.append({"name": name, "access": row["access"]})
    return commands
