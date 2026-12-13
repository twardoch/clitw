# this_file: src/clitwy/cli/commands/agent.py
"""Manage MCP entries and skills in client settings."""

import typer

from clitwy.agents.base import client
from clitwy.cli.output import emit
from clitwy.services import agent_service as service

app = typer.Typer(help="Manage agent configuration and skills.")


def _targets(to: str) -> list[str]:
    return [agent.strip() for agent in to.split(",")]


def _show(ctx: typer.Context, rows: list[dict], dry_run: bool) -> None:
    if dry_run and not (ctx.obj.get("json") or ctx.obj.get("md")):
        for row in rows:
            if row["diff"]:
                typer.echo(row["diff"].rstrip())
    else:
        emit(ctx, rows)


@app.command()
def ls(ctx: typer.Context, scope: str = "user") -> None:
    """List client config paths and which files exist."""
    emit(ctx, service.list_agents(scope))


@app.command()
def status(ctx: typer.Context, to: str | None = None, scope: str = "user") -> None:
    """Show managed exposures and changes made outside clitwy."""
    emit(ctx, service.status(_targets(to) if to else None, scope))


@app.command()
def expose(
    ctx: typer.Context,
    provider: str,
    to: str | None = typer.Option(
        None, "--to", help="Agent list. The self skill defaults to Codex’s shared .agents/skills directory."
    ),
    mode: str = typer.Option("mcp", "--as", help="mcp, skill, both or none"),
    profile: str | None = None,
    scope: str = "user",
    dry_run: bool = False,
) -> None:
    """Expose a provider to one or more comma-separated agents."""
    if to is None and (provider, mode) != ("clitwy", "skill"):
        raise typer.BadParameter("Select one or more agents with --to")
    rows = service.expose(
        provider, _targets(to or "codex"), mode, profile=profile or ctx.obj.get("profile"), scope=scope, dry_run=dry_run
    )
    _show(ctx, rows, dry_run)


@app.command()
def unexpose(
    ctx: typer.Context,
    provider: str,
    to: str = typer.Option(..., "--from", "--to"),
    scope: str = "user",
    dry_run: bool = False,
) -> None:
    """Remove only unmodified, managed entries and skills."""
    _show(ctx, service.unexpose(provider, _targets(to), scope=scope, dry_run=dry_run), dry_run)


@app.command()
def sync(ctx: typer.Context, to: str | None = None, scope: str = "user", dry_run: bool = False) -> None:
    """Refresh managed MCP servers and skills."""
    _show(ctx, service.sync(_targets(to) if to else None, scope, dry_run), dry_run)


@app.command()
def doctor(ctx: typer.Context, to: str | None = None, scope: str = "user") -> None:
    """Report foreign servers and duplicates without displaying credentials."""
    emit(ctx, service.doctor(_targets(to) if to else None, scope))


@app.command()
def restore(ctx: typer.Context, agent: str, at: str | None = None, scope: str = "user") -> None:
    """Restore a timestamped MCP backup, defaulting to the latest."""
    emit(ctx, {"agent": agent, "restored": client(agent, scope).restore(at)})
