# this_file: src/clitwy/gui/routes/dashboard.py
"""Display local prerequisites, installation status and migration dry-run results."""

import shutil
from collections.abc import Callable
from threading import Event

import keyring
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from clitwy.core import paths
from clitwy.core.catalog import overlay_path
from clitwy.core.registry import records
from clitwy.credentials import available_keys
from clitwy.gui.catalog import Snapshot, snapshot
from clitwy.gui.views import command, render, start_job
from clitwy.runtimes import chrome
from clitwy.secrets import profiles
from clitwy.services import migrate_service

from .catalog import _invoke


def _runtimes(request: Request) -> dict:
    tools = {name: "Available" if shutil.which(name.lower()) else "Missing" for name in ("Node", "npm", "uv")}
    tools["Chrome"] = "Available" if "chrome" in chrome.detect() else "Missing"
    tools["OpenCLI extension"] = getattr(request.app.state, "extension", "Not checked")
    return tools


def doctor(request: Request) -> Response:
    args = ["doctor", "--json"]

    def worker(cancel: Event, log: Callable[[str], None]) -> None:
        result = _invoke(args, cancel)
        if result.exit_code or not isinstance(result.data, dict):
            raise ValueError("Doctor failed")
        bridge = result.data["opencli"]
        status = {True: "Connected", False: "Disconnected"}.get(bridge.get("extensionConnected"), "Unavailable")
        if not cancel.is_set():
            request.app.state.extension = status
            log(f"OpenCLI extension · {status}")

    return start_job(request, "Check prerequisites", command(*args), worker)


def dashboard(request: Request) -> Response:
    data = snapshot(request)
    service = data.service()
    counts = dict.fromkeys(sorted({p.backend for p in data.providers.values()}), 0)
    attention = []
    profiles_state = profiles._read()
    keys = available_keys().keys() | profiles_state.env.keys() if service.installed else set()
    vendors = {name: records(paths.registry_dir() / f"{name}.json") for name in ("opencli", "navidm", "clianything")}
    for p in data.providers.values():
        receipt = vendors.get(p.backend, {}).get(p.id)
        reason = ""
        if (
            isinstance(receipt, dict)
            and receipt.get("version")
            and p.source.version
            and receipt["version"] != p.source.version
        ):
            reason = "Update available"
        if service._installed(p):
            counts[p.backend] += 1
            profile = profiles_state.select(p.id)
            if any(a.env and a.env not in keys and a.env not in profile.env for a in p.auth):
                reason = "Authentication required"
            health = data.health.get((p.id, profile.name))
            if health in {
                "Installation check failed",
                "Authentication required",
                "Unreachable",
                "Balance empty",
                "Payment required",
                "Update available",
            }:
                reason = health
        if reason:
            attention.append({"id": p.id, "name": p.name, "reason": reason})
    return render(
        request,
        "dashboard.html",
        "dashboard",
        counts=counts,
        total=len(data.providers),
        installed=sum(counts.values()),
        attention=attention,
        runtimes=_runtimes(request),
        jobs=request.app.state.jobs.history(),
    )


def settings(request: Request) -> Response:
    report = migrate_service.migrate(dry_run=True)
    migration = f"{len(report['changes'])} pending · {len(report['conflicts'])} conflicts"
    locations = {
        "State": paths.home(),
        "Bin": paths.bin_dir(),
        "Launchers": paths.default_bin(),
        "Catalog overlay": overlay_path(),
    }
    backend = keyring.get_keyring()
    name = type(backend).__module__ if backend.priority > 0 else "Private file fallback"
    return render(
        request,
        "settings.html",
        "settings",
        paths={k: str(v) for k, v in locations.items()},
        migration=migration,
        keyring=name,
        command=command("migrate", "--dry-run"),
    )


def refresh(request: Request) -> Response:
    def worker(cancel: Event, log: Callable[[str], None]) -> None:
        data = Snapshot()
        if not cancel.is_set():
            request.app.state.catalog = data
            log(f"Reloaded {len(data.providers)} providers")

    return start_job(request, "Refresh catalog", command("catalog", "--all"), worker)


routes = [
    Route("/", dashboard),
    Route("/dashboard/doctor", doctor, methods=["POST"]),
    Route("/settings", settings),
    Route("/settings/refresh", refresh, methods=["POST"]),
]
