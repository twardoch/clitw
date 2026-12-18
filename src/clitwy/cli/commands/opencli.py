# this_file: src/clitwy/cli/commands/opencli.py
"""Delegate plugin management and browser setup to the pinned runtime."""

from typing import Annotated, Literal

import typer

from clitwy.backends.opencli import OpenCLIBackend, plugins
from clitwy.core.models import RunResult

from ..output import emit

app = typer.Typer(help="Manage OpenCLI plugins and browser integration.")


@app.command()
def plugin(
    ctx: typer.Context,
    action: Literal["install", "ls", "rm", "update"],
    args: Annotated[list[str] | None, typer.Argument()] = None,
) -> None:
    _output(ctx, OpenCLIBackend().plugin(action, args or []))


@app.command()
def commands(ctx: typer.Context, site: Annotated[str | None, typer.Argument()] = None) -> None:
    """List plugin and user commands, optionally for one exact site."""
    rows = OpenCLIBackend().commands(site)
    if ctx.obj["json"] or ctx.obj["md"]:
        emit(ctx, rows)
    else:
        for row in rows:
            typer.echo(f"{row['site']} {row['name']}\t{row['access']}")


@app.command()
def vexy(ctx: typer.Context, site: Annotated[str | None, typer.Argument()] = None) -> None:
    """List the pinned Vexy plugin's sites and commands offline, optionally for one site."""
    rows = [
        {key: row[key] for key in ("site", "name", "access", "description")}
        | {"args": [arg["name"] for arg in row["args"]]}
        for row in plugins.vexy_commands(site)
    ]
    if site is not None and not rows:
        raise typer.BadParameter(f"{site} is not a Vexy site", param_hint="SITE")
    if ctx.obj["json"] or ctx.obj["md"]:
        emit(ctx, rows)
    else:
        for row in rows:
            typer.echo(f"{row['site']} {row['name']}\t{row['access']}")


@app.command(context_settings={"allow_interspersed_args": False})
def run(
    ctx: typer.Context,
    site: str,
    command: str,
    args: Annotated[list[str] | None, typer.Argument()] = None,
    profile: str | None = None,
    allow_write: bool = typer.Option(False, "--allow-write"),
) -> None:
    """Run an installed plugin or user adapter. Put --allow-write before SITE."""
    result = OpenCLIBackend().run_plugin(
        site, command, args or [], profile=profile or ctx.obj["profile"], allow_write=allow_write
    )
    _output(ctx, result)


def _output(ctx: typer.Context, result: RunResult) -> None:
    if ctx.obj["json"]:
        emit(ctx, result)
    else:
        typer.echo(result.stdout, nl=False)
        typer.echo(result.stderr, err=True, nl=False)
    raise typer.Exit(result.exit_code)


@app.command()
def setup_extension(ctx: typer.Context) -> None:
    """Open the Web Store and check the browser extension."""
    emit(ctx, OpenCLIBackend().setup_extension())
