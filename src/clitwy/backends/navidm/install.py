# this_file: src/clitwy/backends/navidm/install.py
"""Install exact connector pins without consulting developer checkouts."""

import json
import os
import re
import shutil
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory

from clitwy.backends.common import job
from clitwy.core import procs
from clitwy.core.errors import NotInstalled, PrereqMissing, Unconfigured, WriteBlocked
from clitwy.core.models import Job, NpmInstall, Options, Provider
from clitwy.core.paths import home, registry_dir
from clitwy.core.registry import install_lock, records, write
from clitwy.runtimes import node, uv

INSTAGRAM = "thenavidm-instagram-mcp"


def receipt(p: Provider) -> dict:
    return records(registry_dir() / "navidm.json").get(p.id, {})


def require(p: Provider) -> str:
    if isinstance(p.install, NpmInstall):
        report = node.require("navidm")
        if p.id == "navidm:imessage" and tuple(map(int, report.details["node"].lstrip("v").split("."))) < (22, 13):
            raise PrereqMissing("iMessage requires Node >=22.13")
        return report.details["prefix"] or ""
    if p.id != "navidm:instagram" or not uv.detect():
        raise PrereqMissing("Instagram requires uv")
    return procs.run(["uv", "tool", "dir", "--bin"]).stdout.strip()


def binary(row: dict, name: str) -> Path:
    base = Path(row["prefix"])
    if row["mode"] == "uv":
        return base / (name + ".exe" if os.name == "nt" else name)
    return base / (name + ".cmd") if os.name == "nt" else base / "bin" / name


def _module(row: dict) -> Path:
    root = Path(row["prefix"])
    return (root if os.name == "nt" else root / "lib") / "node_modules" / row["package"]


def version(row: dict) -> str | None:
    if not row:
        return None
    if row["mode"] == "npx":
        return row["version"]
    if row["mode"] == "uv":
        return uv.list_tools().get(INSTAGRAM)
    file = _module(row) / "package.json"
    if not file.exists():
        return None
    pkg = json.loads(file.read_bytes())
    if pkg["name"] != row["package"]:
        raise WriteBlocked("Unexpected npm package")
    return pkg["version"]


def _hashes(p: Provider, row: dict) -> dict[str, str]:
    launchers = [binary(row, name) for name in p.launchers]
    if p.id == "navidm:whatsapp":
        launchers.append(_module(row) / "bin" / ("whatsapp-mcp.exe" if os.name == "nt" else "whatsapp-mcp"))
    result = {}
    for path in launchers:
        with path.open("rb") as stream:
            result[str(path)] = file_digest(stream, "sha256").hexdigest()
    return result


def installed(p: Provider, row: dict | None = None) -> bool:
    """Check receipts without launching the connector or probing external runtimes."""
    if row is None:
        row = receipt(p)
    package = p.install.package if isinstance(p.install, NpmInstall) else INSTAGRAM
    if row.get("package") != package or row.get("version") != p.source.version:
        return False
    if row.get("mode") == "npx":
        return isinstance(p.install, NpmInstall) and not p.health.get("source_build") and p.id != "navidm:whatsapp"
    if row.get("mode") not in {"global", "source", "uv"} or not row.get("prefix"):
        return False
    try:
        return (row["mode"] == "uv" or version(row) == row["version"]) and _hashes(p, row) == row.get("hashes")
    except (OSError, ValueError, WriteBlocked, KeyError):
        return False


def _build(p: Provider, root: Path) -> str:
    sha = p.source.commit
    if not re.fullmatch(r"https://github.com/thenavidm/[a-z0-9-]+", p.source.origin) or not re.fullmatch(
        "[a-f0-9]{40}", sha or ""
    ):
        raise Unconfigured("Expected a pinned connector repository")
    for args in (
        ["git", "init", "-q"],
        ["git", "fetch", "--depth=1", p.source.origin, sha],
        ["git", "checkout", "--detach", sha],
        ["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
        ["node", "node_modules/typescript/bin/tsc"],
        ["npm", "pack", "--ignore-scripts", "--silent"],
    ):
        procs.run(args, cwd=root, timeout=300)
    (archive,) = root.glob("*.tgz")
    return str(archive)


def _npm(p: Provider, row: dict) -> None:
    package = row["package"]
    with TemporaryDirectory() as tmp:
        spec = _build(p, Path(tmp)) if p.health.get("source_build") else f"{package}@{row['version']}"
        if p.id == "navidm:whatsapp":
            # The pinned release's postinstall URL returns 404 even when npm exits successfully.
            procs.run(
                ["go", "install", f"github.com/thenavidm/whatsapp-mcp/cmd/whatsapp-mcp@{p.source.commit}"],
                env={**os.environ, "GOBIN": tmp},
                timeout=600,
            )
        procs.run(["npm", "i", "-g", "--prefix", row["prefix"], "--ignore-scripts", "--no-audit", spec], timeout=300)
        if p.id == "navidm:whatsapp":
            exe = "whatsapp-mcp.exe" if os.name == "nt" else "whatsapp-mcp"
            shutil.copy2(Path(tmp) / exe, _module(row) / "bin" / exe)


def change(p: Provider, opts: Options, action: str) -> Job:
    def update() -> None:
        path = registry_dir() / "navidm.json"
        with install_lock():
            rows = records(path)
            old = rows.get(p.id, {})
            if not old and action != "install":
                raise NotInstalled(p.id)
            prefix = require(p)
            package = p.install.package if isinstance(p.install, NpmInstall) else INSTAGRAM
            mode = opts.get("mode") or old.get("mode", "npx")
            if mode not in {"npx", "global", old.get("mode")}:
                raise Unconfigured("Choose npx or global")
            if package == INSTAGRAM:
                mode = "uv"
            elif mode == "source" or mode == "npx" and (p.health.get("source_build") or p.id == "navidm:whatsapp"):
                mode = "source"
                prefix = str(home() / "navidm")
            row = {
                "mode": mode,
                "package": package,
                "version": p.source.version,
                "prefix": prefix if mode != "npx" else "",
            }
            if old and any(old[k] != row[k] for k in ("mode", "package", "prefix")):
                raise WriteBlocked("Uninstall the previous connector in its original prefix first")
            if mode != "npx":
                if not prefix or version(row) != old.get("version"):
                    raise WriteBlocked("Missing, foreign or modified installation")
                if old and _hashes(p, old) != old.get("hashes"):
                    raise WriteBlocked("Connector launcher was modified outside clitwy")
                if action == "uninstall":
                    if mode == "uv":
                        uv.uninstall(package)
                    else:
                        procs.run(
                            ["npm", "uninstall", "-g", "--prefix", prefix, "--ignore-scripts", package], timeout=300
                        )
                elif mode == "uv":
                    uv.install(f"git+https://github.com/thenavidm/instagram-mcp.git@{p.source.commit}")
                else:
                    _npm(p, row)
                if version(row) != (None if action == "uninstall" else row["version"]):
                    raise Unconfigured("Connector installation does not match the requested pin")
            if action == "uninstall":
                del rows[p.id]
            else:
                if mode != "npx":
                    row["hashes"] = _hashes(p, row)
                rows[p.id] = row
            write(path, rows)

    return job(action, p, update)
