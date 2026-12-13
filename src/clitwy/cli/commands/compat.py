# this_file: src/clitwy/cli/commands/compat.py
"""Preserve specialised argument parsers and error messages on 2.x routes."""

import typer

from clitwy.api import integration

from .auth import auth, provider_auth

PASSTHROUGH = {"allow_extra_args": True, "ignore_unknown_options": True, "help_option_names": []}


def _dispatch(ctx: typer.Context) -> int:
    command = ctx.info_name
    args = ctx.args
    if ctx.obj["profile"] and command in ("login", "install", "try", "doctor"):
        raise typer.BadParameter("This legacy command does not accept a profile")
    if command in ("info", "search"):
        from clitwy import service_cli

        for flag in ("json", "md"):
            if ctx.obj[flag]:
                args = [*args, f"--{flag}"]
        return getattr(service_cli, command)(args)
    if command == "auth":
        if args and args[0] in ("login", "logout", "refresh", "status"):
            return provider_auth(ctx, args)
        if ctx.obj["profile"]:
            raise typer.BadParameter("Use auth login, logout, refresh or status with a profile")
        return auth(args)
    if command == "check":
        from clitwy.health import main

        return main([*args, *(["--json"] if ctx.obj["json"] else [])], profile=ctx.obj["profile"])
    if command == "doctor" and (ctx.obj["json"] or "--json" in args):
        from clitwy.services.health_service import doctor

        from ..output import emit

        if any(arg != "--json" for arg in args):
            raise typer.BadParameter("Use doctor --json for runtime diagnostics or doctor --help for wrapper checks")
        emit(ctx, doctor())
        return 0
    if command in ("groups", "doctor"):
        from clitwy.utilities import cli

        return cli([command, *args])
    if command == "login":
        from clitwy.mcp.login import cli_login

        return cli_login(args)
    kind = ctx.parent.info_name
    if command == "install":
        from clitwy.builders import mcp_install_main, openapi_install_main

        return (mcp_install_main if kind == "mcp" else openapi_install_main)(args)
    return integration(kind).cli_try(args)


def forward(ctx: typer.Context) -> None:
    raise typer.Exit(_dispatch(ctx))


def register(app: typer.Typer) -> None:
    for command, help_text in {
        "info": "Describe providers, authentication and pricing.",
        "search": "Find providers by purpose, text or tag.",
        "groups": "Manage provider groups.",
        "auth": "Authorize providers or list credentials.",
        "check": "Check installed providers.",
        "doctor": "Check prerequisites and installed wrappers.",
    }.items():
        app.command(command, help=help_text, context_settings=PASSTHROUGH)(forward)
    for kind in ("mcp", "openapi"):
        group = typer.Typer(help=f"Install and check {kind} integrations.")
        app.add_typer(group, name=kind)
        for action in ("install", "try", "login") if kind == "mcp" else ("install", "try"):
            group.command(action, context_settings=PASSTHROUGH)(forward)
