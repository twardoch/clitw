# this_file: src/clitwy/cli/commands/opencli.py
"""Run OpenCLI, set up its browser bridge and manage plugins."""

import sys
from dataclasses import asdict
from typing import Annotated, Literal

import typer

from clitwy.backends.opencli import OpenCLIBackend, plugins
from clitwy.core.models import RunResult
from clitwy.opencli import BrowserProfile, OpenCLI, ProfileError, install

from ..output import emit

app = typer.Typer(help="Run OpenCLI and set up its browser integration.")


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


@app.command(
    context_settings={
        "allow_interspersed_args": False,
        "ignore_unknown_options": True,
        "help_option_names": [],
    }
)
def run(
    ctx: typer.Context,
    args: Annotated[list[str] | None, typer.Argument(help="Exactly what you would type after opencli.")] = None,
) -> None:
    """Run any OpenCLI command: a replacement for typing opencli.

    OpenCLI is installed on first use. If several Chrome profiles are connected, you are asked
    which to use. Commands run as given, including ones that change data.

    Checked mode: start with --allow-write, or put --profile NAME or --json before opencli, to
    use a clitwy profile, hide its secrets and require --allow-write for changes.

    For OpenCLI's own help, use: clitwy opencli run help
    """
    args = args or []
    if args in (["--help"], ["-h"]):
        typer.echo(ctx.get_help())
        return
    allow_write = args[:1] == ["--allow-write"]
    if allow_write or ctx.obj["profile"] or ctx.obj["json"]:
        site, command, *rest = [*args[allow_write:], "", ""][: max(2, len(args) - allow_write)]
        if not site or not command:
            raise typer.BadParameter("Checked mode needs SITE and COMMAND", param_hint="ARGS")
        result = OpenCLIBackend().run_plugin(site, command, rest, profile=ctx.obj["profile"], allow_write=allow_write)
        _output(ctx, result)
    raise typer.Exit(OpenCLI().stream(args, ask=_ask))


def _ask(problem: ProfileError, site: str) -> str | None:
    """Let the person choose a Chrome profile; without a terminal, explain how to."""
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        typer.echo(f"{problem}\n", err=True)
        return None
    typer.echo(f"{problem.message}:", err=True)
    for number, profile in enumerate(problem.profiles, start=1):
        label = f"{profile.alias} ({profile.id})" if profile.alias else profile.id
        typer.echo(f"  {number}. {label}", err=True)
    number = 0
    while not 1 <= number <= len(problem.profiles):
        number = typer.prompt("Number", type=int, err=True)
    chosen = problem.profiles[number - 1]
    if typer.confirm(f"Always use it for {site}?", default=False, err=True):
        OpenCLI().remember(chosen.id, site)
    return chosen.id


@app.command()
def setup(
    ctx: typer.Context,
    upgrade: bool = typer.Option(False, "--upgrade", help="Install the latest OpenCLI 2.x even if one is present."),
    chrome_profile: Annotated[str | None, typer.Option(help="Add the extension to this Chrome profile.")] = None,
) -> None:
    """Install OpenCLI, and Bun if needed, then connect the Chrome extension."""
    found = install(upgrade=upgrade)
    typer.echo(f"OpenCLI {found.version}: {found.path}", err=True)
    _show_profiles(ctx, OpenCLI().setup_extension(chrome_profile=chrome_profile))


@app.command()
def profiles(ctx: typer.Context) -> None:
    """List the Chrome profiles OpenCLI can use."""
    client = OpenCLI()
    client.connected()  # Waits for extensions after a daemon start.
    _show_profiles(ctx, client.profiles())


def _show_profiles(ctx: typer.Context, rows: list[BrowserProfile]) -> None:
    if ctx.obj["json"] or ctx.obj["md"]:
        emit(ctx, [asdict(row) for row in rows])
        return
    for row in rows:
        state = "connected" if row.connected else "not connected"
        typer.echo("\t".join([row.id, row.alias or "-", state, *(["default"] if row.default else [])]))


@app.command()
def use(
    name: Annotated[str, typer.Argument(help="Profile ID or alias from clitwy opencli profiles.")],
    site: Annotated[str | None, typer.Option(help="Only for this OpenCLI site, such as github.")] = None,
) -> None:
    """Choose the Chrome profile to use from now on."""
    profile = OpenCLI().remember(name, site)
    typer.echo(f"{site or 'OpenCLI'} now uses {profile.name}", err=True)


def _output(ctx: typer.Context, result: RunResult) -> None:
    if ctx.obj["json"]:
        emit(ctx, result)
    else:
        typer.echo(result.stdout, nl=False)
        typer.echo(result.stderr, err=True, nl=False)
    raise typer.Exit(result.exit_code)


@app.command()
def setup_extension(
    ctx: typer.Context,
    chrome_profile: Annotated[str | None, typer.Option(help="Add the extension to this Chrome profile.")] = None,
) -> None:
    """Help install the Chrome extension, then list the connected profiles."""
    _show_profiles(ctx, OpenCLI().setup_extension(chrome_profile=chrome_profile))
