# this_file: src/clitwy/cli.py
"""Route CLI arguments without interpreting flags belonging to providers."""

import argparse
import json
import sys
from pathlib import Path

from .__version__ import __version__
from .api import KINDS, catalog, integration, run

UTILITIES = ("groups", "doctor")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(prog="clitwy", description="Install and run MCP and OpenAPI command-line tools.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("info", help="describe providers, authentication and pricing")
    commands.add_parser("search", help="find providers by purpose, text or tag")
    listing = commands.add_parser("catalog", help="list bundled integrations offline")
    listing.add_argument("kind", nargs="?", choices=KINDS)
    output = listing.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="write a name-to-description JSON object")
    output.add_argument("--md", action="store_true", help="write a Markdown section for each provider")
    for kind in KINDS:
        group = commands.add_parser(kind, help=f"install or check {kind} integrations")
        group.add_argument("action", choices=("install", "try", "login") if kind == "mcp" else ("install", "try"))
    commands.add_parser("auth", help="authorize installed providers with browser OAuth or API keys")
    commands.add_parser("check", help="check installed providers for connectivity, authentication and balance")
    commands.add_parser("uninstall", help="remove an integration and exclude it from future setup")
    runner = commands.add_parser("run", help="invoke a provider with its original arguments")
    runner.add_argument("name", metavar="NAME")
    for name in UTILITIES:
        commands.add_parser(name, help=f"run the {name} utility")
    if args[:1] == ["info"]:
        from .service_cli import info

        return info(args[1:])
    if args[:1] == ["search"]:
        from .service_cli import search

        return search(args[1:])
    if args[:1] == ["auth"]:
        return auth(args[1:])
    if args[:1] == ["check"]:
        from .health import main as check

        return check(args[1:])
    if args[:1] == ["uninstall"]:
        from .uninstall import main as uninstall

        return uninstall(args[1:])
    if args[:2] == ["mcp", "login"]:
        from .mcp.login import cli_login

        return cli_login(args[2:])
    if args[:2] == ["mcp", "install"]:
        from .builders import mcp_install_main

        return mcp_install_main(args[2:])
    if args[:1] and args[0] in KINDS and args[1:2] and args[1] in ("install", "try"):
        module = integration(args[0])
        handler = module.cli_install if args[1] == "install" else module.cli_try
        return handler(args[2:])
    if args[:1] and args[0] in UTILITIES:
        from .utilities import cli

        return cli(args)
    if args[:1] == ["run"] and len(args) > 1 and args[1] not in ("-h", "--help"):
        return run(args[1], args[2:])
    options = parser.parse_args(args)
    if options.command == "catalog":
        result = catalog(options.kind)
        if options.json:
            print(json.dumps(result, indent=2))
        elif options.md:
            from . import markdown

            markdown.listing(
                (markdown.section(name, markdown.text(description)) for name, description in result.items()),
                "No providers.",
            )
        else:
            for name, description in result.items():
                print(f"{name}\t{description}")
        return 0
    parser.print_help()
    return 0


def auth(args: list[str] | None = None) -> int:
    """Guide OAuth and API key setup for the current installation."""
    from .credentials import cli_keys
    from .mcp.login import cli_login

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
    from .credentials import cli_keys, installed_keys
    from .mcp.config import legacy_aliases as mcp_aliases
    from .mcp.login import cli_login, packaged_bindings
    from .names import resolve_provider
    from .openapi._catalog import legacy_aliases as api_aliases
    from .paths import uninstalled_names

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
    from .credentials import cli_keys
    from .mcp.login import cli_login

    oauth_status = 0
    if mcp_names is None or mcp_names:
        print("MCP browser authorization", flush=True)
        oauth_status = cli_login([*flags, *(mcp_names or [])], quit_code=130)
        if oauth_status in (2, 130):
            return oauth_status
    print("API key configuration", flush=True)
    key_status = cli_keys(flags) if after_key is None else cli_keys(flags, after_key=after_key)
    return oauth_status or key_status


def provider_main() -> int:
    name = Path(sys.argv[0]).stem.removeprefix("tw-")
    if name in UTILITIES:
        from .utilities import cli

        return cli([name, *sys.argv[1:]])
    return run(name, sys.argv[1:])
