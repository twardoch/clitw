# this_file: src/clitwy/services/health_service.py
"""Installed provider status and local runtime diagnostics."""

from clitwy.backends import BACKENDS, get_backend, resolve
from clitwy.core.errors import ClitwyError
from clitwy.core.models import Provider
from clitwy.secrets.profiles import get_profile
from clitwy.services.catalog_service import CatalogService


def installed() -> list[Provider]:
    catalog = CatalogService()
    return [p for p in catalog.providers.values() if p.id in catalog.installed or p.name in catalog.installed]


def _status(provider: Provider, profile: str | None) -> dict:
    backend = get_backend(provider.backend)
    selected = get_profile(provider.id, profile)
    row = {
        "id": provider.id,
        "name": provider.name,
        "backend": provider.backend,
        "profile": selected.name,
        "installed": None,
        "version": None,
        "auth": {"state": "unknown"},
        "health": {},
        "update_available": None,
    }
    try:
        state = backend.status(provider, selected)
        row.update(state.model_dump(mode="json", exclude_none=True))
        if state.health.get("versionMismatch") is not None:
            row["update_available"] = state.health["versionMismatch"]
        elif state.version and state.health.get("pin"):
            row["update_available"] = state.version != state.health["pin"]
        if not state.auth and state.installed:
            row["auth"] = backend.auth_status(provider, selected).model_dump()
    except (ClitwyError, OSError) as exc:
        row["health"]["error"] = type(exc).__name__
    return row


def status(name: str | None = None, profile: str | None = None) -> list[dict]:
    return [_status(p, profile) for p in ([resolve(name)] if name else installed())]


def check(provider: Provider, profile: str | None = None) -> dict:
    """A local installation check cannot prove remote connectivity or an account balance."""
    row = _status(provider, profile)
    auth = row["auth"]["state"]
    row.update(
        kind=provider.backend,
        connectivity="unknown",
        balance="unknown",
        reason="backend_status",
        authentication={
            "none": "not_required",
            "authenticated": "verified",
            "unconfigured": "required",
            "unauthenticated": "denied",
            "expired": "denied",
        }.get(auth, "unknown"),
    )
    return row


def doctor() -> dict:
    from clitwy.backends.opencli import runtime
    from clitwy.runtimes import chrome, uv
    from clitwy.services.agent_service import list_agents

    reports = {key: get_backend(key).available().model_dump(mode="json") for key in BACKENDS}
    try:
        bridge = runtime.doctor()
    except (ClitwyError, OSError) as exc:
        bridge = {"error": type(exc).__name__}
    return {
        "node": reports["opencli"],
        "uv": uv.detect(),
        "chrome": list(chrome.detect()),
        "opencli": bridge,
        "backends": reports,
        "agents": [a["agent"] for a in list_agents() if a["detected"]],
    }
