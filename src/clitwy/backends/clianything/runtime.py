# this_file: src/clitwy/backends/clianything/runtime.py
"""Construct manager commands and track only installations made by clitwy."""

import re
import shutil
import sys
import tomllib
from hashlib import sha256
from importlib.resources import files
from pathlib import Path

from clitwy.core import procs
from clitwy.core.errors import NotInstalled, PrereqMissing, Unconfigured, WriteBlocked
from clitwy.core.models import NAME, BundleInstall, HarnessInstall, ManualInstall, PackageInstall, Provider
from clitwy.core.registry import install_lock, records, registry_dir, write
from clitwy.runtimes import uv

PIN = tomllib.loads(files("clitwy").joinpath("catalog/pins.toml").read_text())["cli-anything"]["source_commit"]
REPO = "git+https://github.com/HKUDS/CLI-Anything.git"
REGISTRY = "clianything.json"


def launcher(provider: Provider) -> str:
    if len(provider.launchers) != 1 or not re.fullmatch(NAME, provider.launchers[0]):
        raise Unconfigured("Expected one CLI-Anything executable")
    name = provider.launchers[0]
    if Path(name).stem.casefold() == "cli-hub":
        raise Unconfigured("Unsupported launcher")
    return name


def supported(provider: Provider) -> bool:
    system = {"darwin": "macos", "win32": "windows"}.get(sys.platform, sys.platform)
    platforms = [r.name for r in provider.requires if r.kind == "platform"]
    return not platforms or system in platforms


def package(provider: Provider) -> tuple[str, str]:
    spec = provider.install
    if isinstance(spec, ManualInstall):
        raise Unconfigured(f"{provider.id} requires manual installation. {spec.reason}")
    if isinstance(spec, PackageInstall):
        return spec.manager, spec.package
    if isinstance(spec, HarnessInstall) and provider.source.commit == PIN:
        return "uv", "cli-anything-slay-the-spire-ii" if provider.id == "cla:slay_the_spire_ii" else launcher(provider)
    raise Unconfigured(f"Expected a pinned CLI-Anything tool for {provider.id}")


def command(provider: Provider, action: str) -> list[str]:
    manager, name = package(provider)
    if manager == "uv":
        if isinstance(provider.install, HarnessInstall) and action == "install":
            name = f"{REPO}@{PIN}#subdirectory={provider.install.subdirectory}"
        return ["uv", "tool", action, name]
    if manager == "npm":
        return ["npm", "update" if action == "upgrade" else action, "-g", name]
    if manager == "brew" and name == "1password-cli":
        return ["brew", action, "--cask", name]
    if manager == "cargo" and action == "upgrade":
        return ["cargo", "install", "--force", name]
    return [manager, action, name]


def location(provider: Provider) -> Path | None:
    name = launcher(provider)
    if package(provider)[0] == "uv":
        directory = procs.run(["uv", "tool", "dir", "--bin"]).stdout.strip()
        binary = shutil.which(name, path=directory)
    else:
        binary = shutil.which(name)
    return Path(binary).absolute() if binary else None


def receipt(provider: Provider) -> dict:
    row = records(registry_dir() / REGISTRY).get(provider.id)
    if (
        not isinstance(row, dict)
        or not isinstance(row.get("path"), str)
        or isinstance(provider.install, (ManualInstall, BundleInstall))
    ):
        return {}
    manager, name = package(provider)
    path = Path(row["path"])
    if (row.get("manager"), row.get("package")) != (manager, name):
        return {}
    if (
        not path.is_absolute()
        or path.name.removesuffix(".exe").removesuffix(".cmd") != launcher(provider)
        or not path.is_file()
    ):
        return {}
    if sha256(path.read_bytes()).hexdigest() != row.get("digest"):
        return {}
    return row


def change(provider: Provider, action: str) -> None:
    argv = command(provider, action)
    with install_lock():
        registry = registry_dir() / REGISTRY
        rows = records(registry)
        row = receipt(provider)
        path = location(provider)
        if row and path != Path(row["path"]):
            raise WriteBlocked("Tool directory has changed")
        if action == "install":
            if row:
                return
            if path:
                raise WriteBlocked(f"Refusing to replace existing {launcher(provider)}")
        elif not row:
            raise NotInstalled(provider.id)
        manager, name = package(provider)
        if manager == "uv":
            if action == "install" and name in uv.list_tools():
                raise WriteBlocked(f"Refusing to replace existing {name}")
            op = {"install": uv.install, "upgrade": uv.upgrade, "uninstall": uv.uninstall}[action]
            op(argv[-1])
        else:
            procs.run(argv, timeout=300)
        if action == "uninstall":
            del rows[provider.id]
        else:
            if not (path := location(provider)):
                raise PrereqMissing(f"Cannot locate {launcher(provider)} after {action}")
            version = uv.list_tools().get(name) if manager == "uv" else None
            rows[provider.id] = {
                "manager": manager,
                "package": name,
                "path": str(path),
                "version": version,
                "digest": sha256(path.read_bytes()).hexdigest(),
            }
        write(registry, rows)
