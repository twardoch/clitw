# this_file: src/clitwy/services/install_service.py
"""Run the selected backend job and update installed skills after an upgrade."""

from typing import Literal

from clitwy.backends import get_backend, resolve
from clitwy.core.models import Job, Options, Provider
from clitwy.core.registry import install_lock, save_uninstalled, uninstalled_names


def change(action: Literal["install", "upgrade", "uninstall"], name: str, **opts) -> Job:
    provider = resolve(name)
    backend = get_backend(provider.backend)
    options: Options = {k: v for k, v in opts.items() if v is not None}
    if options.get("dry_run") and provider.backend != "clianything":
        raise ValueError("--dry-run requires a CLI-Anything provider")
    op = {"install": backend.install, "upgrade": backend.upgrade, "uninstall": backend.uninstall}[action]
    if action == "install" and options.get("restore") and provider.backend in ("openapi", "mcp"):
        job = _install(provider, options)
    else:
        job = op(provider, options)
    if options.get("dry_run") or job.state != "succeeded":
        return job
    from clitwy.builders import sync_shims

    sync_shims(provider, action)
    if action == "upgrade":
        from clitwy.agents.skills import sync
        from clitwy.core.errors import ClitwyError

        try:
            sync(provider)
        except (ClitwyError, OSError, ValueError) as exc:
            raise ClitwyError(f"{provider.id} upgraded but skill sync failed ({type(exc).__name__})") from None
    return job


def _install(provider: Provider, options: Options) -> Job:
    """Only explicit installs can lift an exclusion. Restore it on failure."""
    backend = get_backend(provider.backend)
    with install_lock():
        removed = uninstalled_names()
        if provider.name not in removed:
            return backend.install(provider, options)
        save_uninstalled(removed - {provider.name})
        completed = False
        try:
            job = backend.install(provider, options)
            completed = job.state == "succeeded"
            return job
        finally:
            if not completed:
                save_uninstalled(removed)
