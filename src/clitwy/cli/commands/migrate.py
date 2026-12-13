# this_file: src/clitwy/cli/commands/migrate.py
"""Compatibility launcher migration."""

from pathlib import Path

import typer

from clitwy.cli.output import emit
from clitwy.services.migrate_service import migrate as restore


def migrate(
    ctx: typer.Context,
    bin_dir: Path | None = None,
    dry_run: bool = typer.Option(False, "--dry-run"),
    auto: bool = typer.Option(False, "--auto", help="Restore launchers only."),
    confirm: bool = typer.Option(
        False, "--confirm", help="Copy reviewed credentials into default profiles and retain credentials.json."
    ),
) -> None:
    """Restore installed 2.x commands and aliases and optionally import saved keys."""
    report = restore(bin_dir, dry_run=dry_run, auto=auto, confirm=confirm)
    if ctx.obj["json"] or ctx.obj["md"]:
        emit(ctx, report)
    else:
        changes = ", ".join(report["changes"])
        typer.echo(("Would restore " if dry_run else "Restored ") + changes if changes else "No launcher changes.")
        if report["state"]["legacy_env"]:
            typer.echo("Legacy variables: " + ", ".join(report["state"]["legacy_env"]))
        for name in report["conflicts"]:
            typer.echo(f"{name}: occupied or modified, retained", err=True)
        if report["imported"]:
            typer.echo(("Would import " if dry_run else "Imported ") + ", ".join(report["imported"]))
        elif report["state"]["credentials"] and not (auto or confirm):
            typer.echo("Run clitwy migrate --confirm to copy reviewed credentials into default profiles.")
        for path in report["credential_conflicts"]:
            typer.echo(f"{path}: existing setting or secret retained", err=True)
    if report["conflicts"] or report["credential_conflicts"]:
        raise typer.Exit(1)
