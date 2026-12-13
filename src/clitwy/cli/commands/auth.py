# this_file: src/clitwy/cli/commands/auth.py
"""Keep the 2.x bulk sign-in and resume order."""

import argparse
import sys
from pathlib import Path

import typer


def auth(args: list[str] | None = None) -> int:
    """Guide OAuth and API key setup for the current installation."""
    from clitwy.credentials import cli_keys
    from clitwy.mcp.login import cli_login
    from clitwy.notices import aliases

    aliases()
    args = sys.argv[1:] if args is None else args
    if args[:1] == ["keys"]:
        return cli_keys(args[1:])
    if args[:1] == ["oauth"]:
        return cli_login(args[1:])

    parser = argparse.ArgumentParser(
        prog="mcxadmin-auth" if Path(sys.argv[0]).stem == "mcxadmin-auth" else "clitwy auth",
        description=auth.__doc__,
        epilog="Use 'clitwy auth oauth' or 'clitwy auth keys' to select a method.",
    )
    parser.add_argument("--list", action="store_true", help="show OAuth and API key status without prompting")
    parser.add_argument("--skip-through", metavar="NAME", help="resume bulk authorization after this provider")
    parser.add_argument("names", nargs="*", metavar="NAME", help="select installed providers, or use all (default)")
    opts = parser.parse_args(args)
    names = [] if opts.names == ["all"] else opts.names
    if opts.skip_through is not None and names:
        parser.error("--skip-through requires bulk authorization (all or no provider names)")
    flags = ["--list"] if opts.list else []
    if names or opts.skip_through is not None:
        return _auth_select(parser, names, opts.skip_through, flags)
    return _auth_all(flags)


def _auth_select(parser: argparse.ArgumentParser, names: list[str], skip_through: str | None, flags: list[str]) -> int:
    from clitwy.credentials import cli_keys, installed_keys
    from clitwy.mcp.config import legacy_aliases as mcp_aliases
    from clitwy.mcp.login import cli_login, packaged_bindings
    from clitwy.names import resolve_provider
    from clitwy.openapi._catalog import legacy_aliases as api_aliases
    from clitwy.paths import uninstalled_names

    try:
        key_names = installed_keys()
        bindings = packaged_bindings()
        removed = uninstalled_names() if skip_through is not None else set()
    except (OSError, KeyError, ValueError, TypeError):
        print("Cannot read the installed authorization inventory.", file=sys.stderr)
        return 1
    mcp_names = {binding.name for binding in bindings}
    aliases = {**api_aliases(), **mcp_aliases()}
    candidates = key_names.keys() | mcp_names
    try:
        if skip_through is not None:
            removed_oauth = {name for name in removed if name.endswith("-mcpo")}
            marker = resolve_provider(skip_through, candidates | removed_oauth, aliases)
        else:
            names = [resolve_provider(name, candidates, aliases) for name in names]
    except ValueError as exc:
        parser.error(str(exc))

    if skip_through is not None:
        if marker.endswith("-mcpo") or (marker in mcp_names and not key_names.get(marker)):
            return _auth_all(flags, mcp_names=sorted(name for name in mcp_names if name > marker))
        if variables := key_names.get(marker):
            return _auth_all(flags, mcp_names=[], after_key=max(variables))
        parser.error(f"{marker} has no configured sign-in method.")

    keys = [name for name in names if key_names.get(name)]
    oauth = [name for name in names if name in mcp_names and name.endswith("-mcpo")]
    if keys and (status := cli_keys([*flags, *keys])):
        return status
    if oauth:
        return cli_login([*flags, *oauth])
    if not keys:
        print("Selected providers have no configured sign-in method.")
    return 0


def _auth_all(flags: list[str], *, mcp_names: list[str] | None = None, after_key: str | None = None) -> int:
    from clitwy.credentials import cli_keys
    from clitwy.mcp.login import cli_login

    oauth_status = 0
    if mcp_names is None or mcp_names:
        print("MCP browser authorization", flush=True)
        oauth_status = cli_login([*flags, *(mcp_names or [])], quit_code=130)
        if oauth_status in (2, 130):
            return oauth_status
    print("API key configuration", flush=True)
    key_status = cli_keys(flags) if after_key is None else cli_keys(flags, after_key=after_key)
    return oauth_status or key_status


def provider_auth(ctx: typer.Context, argv: list[str]) -> int:
    from clitwy.backends import registry, resolve
    from clitwy.secrets.profiles import get_profile
    from clitwy.services import auth_service

    from ..output import emit, show_job

    parser = argparse.ArgumentParser(prog="clitwy auth")
    parser.add_argument("action", choices=("login", "logout", "refresh", "status"))
    parser.add_argument("provider")
    parser.add_argument("--profile", default=ctx.obj["profile"])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    ctx.obj["json"] |= args.json
    provider = resolve(args.provider)
    profile = get_profile(provider.id, args.profile)
    if args.action == "status":
        emit(ctx, auth_service.status(provider, profile, registry=registry()))
    else:
        show_job(ctx, getattr(auth_service, args.action)(provider, profile, {}, registry=registry()))
    return 0
