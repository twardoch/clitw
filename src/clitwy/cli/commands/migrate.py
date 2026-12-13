# this_file: src/clitwy/cli/commands/migrate.py
"""Compatibility launcher migration."""

from pathlib import Path

import typer

from clitwy.cli.output import emit
from clitwy.services.migrate_service import migrate as restore


def migrate(ctx: typer.Context, bin_dir: Path | None = None, dry_run: bool = typer.Option(False, "--dry-run")) -> None:
    """Restore installed 2.x commands and aliases without touching credentials."""
    report = restore(bin_dir, dry_run=dry_run)
    if ctx.obj["json"] or ctx.obj["md"]:
        emit(ctx, report)
    else:
        changes = ", ".join(report["changes"])
        typer.echo(("Would restore " if dry_run else "Restored ") + changes if changes else "No changes.")
        for name in report["conflicts"]:
            typer.echo(f"{name}: occupied or modified, retained", err=True)
    if report["conflicts"]:
        raise typer.Exit(1)
