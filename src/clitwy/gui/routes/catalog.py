# this_file: src/clitwy/gui/routes/catalog.py
"""Offline catalog and provider actions. Only explicit jobs invoke discovery or health probes."""

import re
import sys
from collections.abc import Callable
from threading import Event

from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from clitwy.backends import get_backend
from clitwy.core import procs
from clitwy.core.errors import ClitwyError
from clitwy.core.models import Provider, RunResult
from clitwy.core.registry import uninstalled_names
from clitwy.gui.catalog import search, snapshot
from clitwy.gui.exposures import exposure_status
from clitwy.gui.identity import provider_context
from clitwy.gui.views import command, render, start_job
from clitwy.openapi.state import valid_url
from clitwy.secrets.profiles import get_profile

DISCOVERY = ["--refresh", "--list", "--compact", "--json"]


def catalog(request: Request) -> Response:
    return render(request, "catalog.html", "catalog", **search(request))


def _provider(request: Request) -> Provider:
    provider = snapshot(request).providers.get(request.path_params["provider_id"])
    if provider is None:
        raise HTTPException(404)
    return provider


def _discoverable(p: Provider) -> bool:
    return p.backend in {"mcp", "openapi", "graphql"} or (p.backend == "local" and "mcp" in p.kind)


def _restore(p: Provider) -> bool:
    return p.backend in {"mcp", "openapi"} and p.name in uninstalled_names()


def detail(request: Request) -> Response:
    p = _provider(request)
    data = snapshot(request)
    identity = provider_context(p, request.query_params.get("profile"))
    key = p.id, identity["profile"]
    installed = data.service().info(p.id)["availability"] == "installed"
    version = ""
    if installed and p.backend in {"opencli", "navidm"}:
        version = p.source.version or ""
    elif installed:
        try:
            state = get_backend(p.backend).status(p, get_profile(*key))
            version = state.version or ""
        except (ClitwyError, OSError):
            version = "Unavailable"
    commands = [c["name"] for c in getattr(p.install, "commands", []) if "name" in c]
    return render(
        request,
        "provider.html",
        "catalog",
        provider=p,
        **identity,
        installed=installed,
        version=version,
        manual=getattr(p.install, "reason", ""),
        pricing=p.pricing.get("price_model"),
        restore=_restore(p),
        commands=data.commands.get(key, commands) if installed else commands,
        discovery_available=_discoverable(p),
        health=data.health.get(key, "Not checked this session"),
        jobs=[j for j in request.app.state.jobs.history() if j.provider_id == p.id],
        **exposure_status(provider_id=p.id),
    )


def _invoke(args: list[str], cancel: Event) -> RunResult:
    return procs.run([sys.executable, "-m", "clitwy", *args], check=False, cancel=cancel, timeout=630)


def _health(report: dict) -> str:
    if report.get("update_available"):
        return "Update available"
    if report.get("health", {}).get("error") or report.get("installed") is False:
        return "Installation check failed"
    if report.get("authentication") in {"denied", "required"}:
        return "Authentication required"
    if report.get("http_status") == 402:
        return "Payment required"
    if report.get("connectivity") == "unreachable":
        return "Unreachable"
    if report.get("balance") == "empty":
        return "Balance empty"
    if report.get("connectivity") == "reachable":
        return "Reachable"
    return "Installed · connectivity unknown" if report.get("installed") else "Inconclusive"


def _probe(request: Request, p: Provider, action: str, profile: str | None) -> Response:
    data = snapshot(request)
    if data.service().info(p.id)["availability"] != "installed" or (action == "discover" and not _discoverable(p)):
        raise ValueError("Action unavailable")
    selected = get_profile(p.id, profile).name
    key = p.id, selected
    args = ["--profile", selected]
    args.extend(["check", p.id, "--json"] if action == "check" else ["run", p.id, *DISCOVERY])

    def worker(cancel: Event, log: Callable[[str], None]) -> None:
        result = _invoke(args, cancel)
        if cancel.is_set():
            return
        if action == "check":
            if not isinstance(result.data, list) or len(result.data) != 1 or not isinstance(result.data[0], dict):
                raise ValueError("Check failed")
            status = _health(result.data[0])
            data.health[key] = status
            log(status)
            return
        tools = result.data
        if (
            result.exit_code
            or not isinstance(tools, list)
            or not all(isinstance(t, str) and re.fullmatch(r"[\w.:-]+", t) for t in tools)
        ):
            raise ValueError("Discovery failed")
        if not cancel.is_set():
            data.commands[key] = tools
            log(f"Discovered {len(tools)} commands")

    return start_job(request, action.title(), command(*args), worker, p.id)


def _submit(request: Request, fields: dict) -> Response:
    p = _provider(request)
    action = request.path_params["action"]
    if action in {"discover", "check"}:
        return _probe(request, p, action, fields.get("profile") or None)
    if action not in {"install", "upgrade", "uninstall"}:
        raise HTTPException(404)
    args = [action, p.id]
    if action == "install":
        if _restore(p):
            args.append("--restore")
        base = fields.get("base_url", "")
        if base or (p.backend == "openapi" and not p.install.base):
            if p.backend != "openapi" or p.install.base or not valid_url(base, base=True) or not base.isprintable():
                raise ValueError("Invalid base URL")
            args.extend(["--base-url", base])

    def worker(cancel: Event, log: Callable[[str], None]) -> None:
        if cancel.is_set():
            return
        log(f"{action.title()} {p.id}")
        result = _invoke(args, cancel)
        snapshot(request).invalidate(p.id)
        if result.exit_code:
            raise ValueError("Provider operation failed")

    return start_job(request, action.title(), command(*args), worker, p.id)


async def submit(request: Request) -> Response:
    async with request.form() as fields:
        if not all(isinstance(value, str) for value in fields.values()):
            raise ValueError("Unexpected upload")
        return await run_in_threadpool(_submit, request, dict(fields))


routes = [
    Route("/catalog", catalog),
    Route("/providers/{provider_id}", detail),
    Route("/providers/{provider_id}/{action}", submit, methods=["POST"]),
]
