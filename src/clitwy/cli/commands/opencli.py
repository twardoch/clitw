# this_file: src/clitwy/cli/commands/opencli.py
"""Delegate plugin management and browser setup to the pinned runtime."""

from typing import Annotated, Literal

import typer

from clitwy.backends.opencli import OpenCLIBackend

from ..output import emit

app = typer.Typer(help="Manage OpenCLI plugins and browser integration.")


@app.command()
def plugin(
    ctx: typer.Context,
    action: Literal["install", "ls", "rm", "update"],
    args: Annotated[list[str] | None, typer.Argument()] = None,
) -> None:
    result = OpenCLIBackend().plugin(action, args or [])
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
