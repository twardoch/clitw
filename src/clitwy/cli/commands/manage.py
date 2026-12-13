# this_file: src/clitwy/cli/commands/manage.py
"""Unified installation and upgrade jobs."""

import sys
from contextlib import redirect_stdout
from typing import Literal

import typer
from rich.console import Console

from clitwy.backends import resolve
from clitwy.names import UnknownProvider
from clitwy.services.install_service import change

from ..output import show_job


def _change(ctx: typer.Context, name: str, **opts) -> None:
    with Console(stderr=True).status(f"{ctx.info_name} {name}"), redirect_stdout(sys.stderr):
        result = change(ctx.info_name, name, **opts)
    show_job(ctx, result)


def install(
    ctx: typer.Context,
    name: str,
    base_url: str | None = None,
    restore: bool = typer.Option(False, "--restore", help="Re-enable a previously uninstalled 2.x provider."),
    mode: Literal["global", "npx"] | None = None,
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    """Install a provider by ID or legacy name."""
    _change(ctx, name, base_url=base_url, mode=mode, dry_run=dry_run, restore=restore)


def upgrade(ctx: typer.Context, name: str, dry_run: bool = typer.Option(False, "--dry-run")) -> None:
    """Upgrade an installed provider."""
    _change(ctx, name, dry_run=dry_run)


def uninstall(ctx: typer.Context, name: str) -> None:
    """Remove NAME by ID or by the name shown in catalog or auth --list."""
    from clitwy.uninstall import main

    try:
        provider = resolve(name)
    except UnknownProvider:
        if ":" in name:
            raise
        raise typer.Exit(main([name])) from None
    if (
        not ctx.obj["json"]
        and not ctx.obj["md"]
        and ":" not in name
        and provider.backend in ("openapi", "mcp")
        and not getattr(provider, "_custom", False)
    ):
        raise typer.Exit(main([provider.name]))
    _change(ctx, name)


def manage(app: typer.Typer) -> None:
    app.command()(install)
    app.command()(upgrade)
    app.command()(uninstall)
