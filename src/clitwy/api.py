# this_file: src/clitwy/api.py
"""Public Python API shared by the console entry points."""

from __future__ import annotations

import importlib
from collections.abc import Sequence
from types import ModuleType
from typing import TYPE_CHECKING

from .paths import uninstalled_names

if TYPE_CHECKING:
    from pathlib import Path

    from .core.models import AuthState, Job, RunResult
    from .services.profile_service import ProfileList

KINDS = ("openapi", "mcp")


def integration(kind: str) -> ModuleType:
    if kind not in KINDS:
        raise ValueError(f"Unknown integration kind {kind!r}. Choose openapi or mcp.")
    return importlib.import_module(f"clitwy.{kind}")


def catalog(kind: str | None = None) -> dict[str, str]:
    """Return bundled integration names and descriptions without contacting providers."""
    entries = {}
    for group in (kind,) if kind else KINDS:
        entries.update(integration(group).catalog())
    return {name: entries[name] for name in sorted(entries.keys() - uninstalled_names())}


def run(
    name: str, args: Sequence[str] = (), *, capture: bool = False, profile: str | None = None, allow_write: bool = False
) -> int | RunResult:
    """Run a provider. Capture streams and parsed JSON only when requested."""
    from .services.run_service import run as invoke

    result = invoke(name, args, capture=capture, profile=profile, allow_write=allow_write)
    if capture:
        return result
    return result.exit_code


def search(query: str = "", **filters) -> list[dict]:
    """Filter the merged catalog without running providers."""
    from .services.catalog_service import CatalogService

    return CatalogService().search(query, **filters)


def info(name: str) -> dict:
    from .backends import resolve
    from .services.catalog_service import CatalogService

    return CatalogService().info(resolve(name).id)


def vexy_commands(site: str | None = None) -> list[dict]:
    """Return the pinned Vexy OpenCLI plugin's commands offline, optionally for one site."""
    from .backends.opencli.plugins import vexy_commands as rows

    return rows(site)


def install(name: str, **options) -> Job:
    from .services.install_service import change

    return change("install", name, **options)


def uninstall(name: str) -> Job:
    from .services.install_service import change

    return change("uninstall", name)


def auth_status(name: str, profile: str | None = None) -> AuthState:
    from .backends import registry, resolve
    from .secrets.profiles import get_profile
    from .services.auth_service import status

    provider = resolve(name)
    return status(provider, get_profile(provider.id, profile), registry=registry())


def profiles(name: str) -> ProfileList:
    from .backends import resolve
    from .services.profile_service import profile_list

    return profile_list(resolve(name).id)


def expose(
    name: str,
    agents: list[str],
    mode: str = "mcp",
    *,
    scope: str = "user",
    profile: str | None = None,
    dry_run: bool = False,
) -> list[dict]:
    from .services.agent_service import expose as publish

    return publish(name, agents, mode, scope=scope, profile=profile, dry_run=dry_run)


def check(
    name: str | Sequence[str] | None = None,
    *,
    profile: str | None = None,
    env_file: Path | None = None,
    timeout: float = 25,
    jobs: int = 8,
    allow_paid: bool = False,
) -> list[dict]:
    """Probe installed providers and return the same reports as check --json."""
    from .health import probe_reports

    selectors = [name] if isinstance(name, str) else list(name or [])
    reports = probe_reports(
        selectors, profile=profile, env_file=env_file, timeout=timeout, jobs=jobs, allow_paid=allow_paid
    )
    return sorted(reports, key=lambda report: report["name"])
