# this_file: src/clitwy/cli/__init__.py
"""Public Typer app and compatibility entry points."""

import json as jsonlib
import os
import sys
from pathlib import Path
from typing import Annotated, Literal

import typer
from pydantic import ValidationError
from typer.core import TyperGroup

from clitwy import notices
from clitwy.__version__ import __version__
from clitwy.api import catalog, run
from clitwy.core.errors import ClitwyError

from .commands import agent, opencli, settings, skill
from .commands.auth import auth as auth
from .commands.compat import register
from .commands.manage import manage
from .commands.migrate import migrate
from .output import emit


class Root(TyperGroup):
    def get_help(self, ctx: typer.Context) -> str:
        notices.aliases()
        notices.prompt(ctx.params.get("home"))
        return super().get_help(ctx)

    def invoke(self, ctx: typer.Context):
        try:
            return super().invoke(ctx)
        except (ClitwyError, ValueError, OSError) as exc:
            message = "Invalid configuration" if isinstance(exc, ValidationError) else str(exc)
            typer.echo(message, err=True)
            raise typer.Exit(getattr(exc, "exit_code", 2)) from None


app = typer.Typer(cls=Root, context_settings={"help_option_names": ["-h", "--help"]}, pretty_exceptions_enable=False)


@app.callback(invoke_without_command=True)
def root(
    ctx: typer.Context,
    json: bool = typer.Option(False, "--json"),
    md: bool = typer.Option(False, "--md"),
    home: Annotated[Path | None, typer.Option(is_eager=True)] = None,
    profile: str | None = None,
    verbose: bool = typer.Option(False, "--verbose", "-v"),
    version: bool = typer.Option(False, "--version"),
) -> None:
    """Discover, install and run command-line providers."""
    notices.aliases()
    if json and md:
        raise typer.BadParameter("Choose --json or --md")
    ctx.obj = {"json": json, "md": md, "profile": profile, "verbose": verbose, "home": home}
    if home:
        old = os.environ.get("CLITWY_HOME")
        os.environ["CLITWY_HOME"] = str(home.expanduser().resolve())
        ctx.call_on_close(
            lambda: os.environ.pop("CLITWY_HOME", None) if old is None else os.environ.update(CLITWY_HOME=old)
        )
    if ctx.invoked_subcommand != "migrate" and not os.getenv("_CLITWY_SHIM"):
        notices.prompt()
    if version:
        typer.echo(__version__)
        raise typer.Exit()
    if not ctx.invoked_subcommand:
        typer.echo(ctx.get_help())
        return
    if verbose:
        typer.echo(f"clitwy {__version__} {ctx.invoked_subcommand}", err=True)


@app.command("catalog")
def listing(
    ctx: typer.Context,
    kind: Literal["mcp", "openapi"] | None = typer.Argument(None),
    backend: str | None = None,
    all: bool = typer.Option(False, "--all", help="Include every backend, keyed by provider ID."),
    json: bool = typer.Option(False, "--json"),
    md: bool = typer.Option(False, "--md"),
) -> None:
    """List bundled integrations offline."""
    from clitwy import markdown

    json = json or ctx.obj["json"]
    md = md or ctx.obj["md"]
    if json and md:
        raise typer.BadParameter("Choose --json or --md")
    if all or backend:
        from clitwy.backends import BACKENDS
        from clitwy.core.catalog import load_catalog

        if kind or (backend and backend not in BACKENDS):
            raise typer.BadParameter("Choose a legacy kind or use --all or --backend BACKEND")
        result = {p.id: p.description for p in load_catalog().values() if not backend or p.backend == backend}
    else:
        result = catalog(kind)
    if json:
        print(jsonlib.dumps(result, indent=2))
    elif md:
        markdown.listing(
            (markdown.section(name, markdown.text(description)) for name, description in result.items()),
            "No providers.",
        )
    else:
        for name, description in result.items():
            print(f"{name}\t{description}")


@app.command("run", context_settings={"allow_interspersed_args": False})
def invoke(
    ctx: typer.Context,
    name: str,
    args: Annotated[list[str] | None, typer.Argument()] = None,
    profile: str | None = None,
    allow_write: bool = typer.Option(False, "--allow-write"),
) -> None:
    """Pass all arguments after NAME directly to the provider."""
    if name.startswith("tw-"):
        notices.deprecated("tw-*", "mcx-*")
    if os.environ.pop("_CLITWY_SHIM", None) == name and name.startswith("mcx-"):
        notices.auto_migrate(name)
    raise typer.Exit(run(name, args or [], profile=profile or ctx.obj["profile"], allow_write=allow_write))


@app.command()
def serve(ctx: typer.Context, provider: str, profile: str | None = None) -> None:
    """Launch a configured MCP provider on stdio."""
    from clitwy.agents.shim import serve as launch

    launch(provider, profile or ctx.obj["profile"])


@app.command()
def status(
    ctx: typer.Context,
    provider: str | None = typer.Argument(None),
    profile: str | None = None,
    json: bool = typer.Option(False, "--json"),
) -> None:
    """Inspect one provider or all installed providers."""
    from clitwy.services.health_service import status as inspect

    ctx.obj["json"] |= json
    emit(ctx, inspect(provider, profile or ctx.obj["profile"]))


@app.command()
def gui(
    port: int = typer.Option(0, min=0, max=65535, help="Local port, or 0 to select a free port."),
    no_browser: bool = typer.Option(False, "--no-browser", help="Print the private URL without opening it."),
) -> None:
    """Open the local administration interface."""
    from importlib.util import find_spec

    if any(find_spec(module) is None for module in ("jinja2", "uvicorn", "starlette", "python_multipart")):
        raise typer.BadParameter("Install the GUI extra with uv tool install 'clitwy[gui]'")
    from clitwy.gui.server import serve as launch

    launch(port, no_browser)


register(app)
manage(app)
app.command()(migrate)
app.add_typer(settings.env, name="env")
app.add_typer(settings.secret, name="secret")
app.add_typer(settings.profile, name="profile")
app.add_typer(agent.app, name="agent")
app.add_typer(skill.app, name="skill")
app.add_typer(opencli.app, name="opencli")


def main(argv: list[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else argv
    try:
        # On Windows Typer expands * ~ and %VAR%. OpenCLI must get its arguments as typed.
        expand = argv is None and "opencli" not in given
        return app(args=None if expand else given, prog_name="clitwy", standalone_mode=False) or 0
    except typer.Abort:  # Ctrl+C or Ctrl+D at a question.
        typer.echo("Cancelled", err=True)
        return 130
    except typer.TyperException as exc:
        typer.echo(str(exc), err=True)
        raise SystemExit(getattr(exc, "exit_code", 2)) from None


def provider_main() -> int:
    notices.aliases()
    name = Path(sys.argv[0]).stem.removeprefix("tw-")
    if name.startswith("mcx-"):
        notices.auto_migrate(name)
    if name in ("groups", "doctor"):
        from clitwy.utilities import cli

        return cli([name, *sys.argv[1:]])
    return run(name, sys.argv[1:])
