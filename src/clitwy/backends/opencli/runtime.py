# this_file: src/clitwy/backends/opencli/runtime.py
"""OpenCLI npm ownership, transport and runtime discovery."""

import os
import re
import socket
import sys
import time
import tomllib
import webbrowser
from contextlib import suppress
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
    paths = [row.get("prefix"), row.get("script", row.get("prefix"))] if isinstance(row, dict) else [None]
    return (
        all(isinstance(path, str) and Path(path).is_absolute() and "\x00" not in path for path in paths)
        and isinstance(row.get("managed"), bool)
        and isinstance(row.get("version"), str)
        and bool(row["version"])
    )


def script(row: dict) -> Path:
    """The OpenCLI entry point a receipt refers to: ours in npm, or one that was already there."""
    return Path(row["script"]) if "script" in row else entry(row["prefix"])


def locate() -> opencli.Installation | None:
    """Find the npm copy, or a newer compatible one such as a Bun installation."""
    prefix = probe("npm", "prefix", "-g")
    owned = entry(prefix) if prefix and entry(prefix).is_file() else None
    found = opencli.find()
    if found and not opencli.version_of(found.path):
        found = None  # A launcher of unknown origin is not enough for the checked inventory.
    if owned:
        version = opencli.version_of(owned) or PIN["version"]
        if opencli.compatible(version) and (not found or opencli.newer_or_equal(version, found.version)):
            return opencli.Installation(owned, version, ("node", str(owned)))
    return found


def command() -> list[str]:
    if found := locate():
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
    """Register a site. Use the OpenCLI that is there; install the pinned one only if there is none."""
    with install_lock():
        path = registry_dir() / "opencli.json"
        rows = records(path)
        if not all(valid_receipt(row) for row in rows.values()):
            raise Unconfigured("Invalid OpenCLI registry")
        if action != "install" and provider.id not in rows:
            raise NotInstalled(provider.id)
        if action == "uninstall":
            _remove(rows, provider.id)
        else:
            old = rows.get(provider.id)
            rows[provider.id] = _receipt(rows, upgrade=action == "upgrade")
        write(path, rows)
        if action != "uninstall" and old:
            _mention_leftover(rows, old)


def _real(path: Path) -> str:
    """Compare copies by their real location: an npm prefix can be a link."""
    return os.path.normcase(os.path.realpath(path))


def _in_use(rows: dict, path: Path) -> bool:
    return any(_real(script(row)) == _real(path) for row in rows.values())


def _receipt(rows: dict, *, upgrade: bool) -> dict:
    """Describe the copy to use. It is ours only if we install it here, or a receipt has this very version of it."""
    found = locate()
    ours = [
        row
        for row in rows.values()
        if found and row["managed"] and row["version"] == found.version and _real(script(row)) == _real(found.path)
    ]
    outdated = found and not opencli.newer_or_equal(found.version, PIN["version"])
    if found and not (ours and upgrade and outdated):
        if ours:
            return {"prefix": ours[0]["prefix"], "version": found.version, "managed": True}
        package = str(found.path.parents[2])
        return {"prefix": package, "version": found.version, "managed": False, "script": str(found.path)}
    prefix = node.require("opencli").details["prefix"]
    if not prefix:
        raise Unconfigured("Cannot determine npm prefix")
    target = entry(prefix)
    replaced = [row for row in ours if _real(script(row)) == _real(target)]
    if target.exists() and not replaced:
        raise Unconfigured("npm has an incompatible OpenCLI. Run: clitwy opencli setup --upgrade")
    procs.run(["npm", "i", "-g", f"{PIN['npm']}@{PIN['version']}"], timeout=180)
    if probe("node", str(target), "--version") != PIN["version"]:
        raise Unconfigured("OpenCLI version mismatch")
    for row in replaced:
        row["version"] = PIN["version"]
    return {"prefix": prefix, "version": PIN["version"], "managed": True}


def _mention_leftover(rows: dict, old: dict) -> None:
    """Say how to remove a copy of ours that no site uses any more. Only the user removes it."""
    path = script(old)
    if not old["managed"] or _in_use(rows, path) or opencli.version_of(path) != old["version"]:
        return
    argv = ["npm", "uninstall", "-g", "--prefix", old["prefix"], PIN["npm"]]
    with suppress(OSError, ValueError):  # The site has moved already.
        print(
            f"clitwy no longer uses the OpenCLI it installed at {path}. To remove it: {procs.shown(argv)}",
            file=sys.stderr,
        )


def _remove(rows: dict, provider_id: str) -> None:
    """Drop a site, and with the last one the npm copy that clitwy installed."""
    receipt = rows.pop(provider_id)
    if not receipt["managed"] or _in_use(rows, script(receipt)) or not script(receipt).is_file():
        return
    if _real(node.require("opencli").details["prefix"] or "") != _real(receipt["prefix"]):
        raise Unconfigured("npm prefix changed")
    if probe("node", str(script(receipt)), "--version") == receipt["version"]:
        procs.run(["npm", "uninstall", "-g", PIN["npm"]], timeout=180)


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
