# this_file: src/clitwy/cli/commands/skill.py
"""Preview, publish and refresh agent instructions."""

import typer

from clitwy.agents import skills
from clitwy.agents.skill_sources import SPECIAL
from clitwy.backends import resolve
from clitwy.cli.output import emit
from clitwy.core.catalog import load_catalog
from clitwy.core.models import Provider

app = typer.Typer(help="Manage provider skills. For one skill for all, install cli-anything or opencli-usage.")


def _provider(name: str) -> Provider | str:
    return name if name in SPECIAL else resolve(name)


@app.command()
def ls(ctx: typer.Context) -> None:
    """List installed skills and flag changed or stale copies."""
    emit(ctx, skills.list_skills(load_catalog()))


@app.command()
def show(ctx: typer.Context, name: str) -> None:
    """Preview a provider or meta-skill."""
    doc = skills.document(_provider(name))
    if ctx.obj.get("json"):
        emit(ctx, doc)
    else:
        typer.echo(doc.markdown)


@app.command()
def install(ctx: typer.Context, name: str, to: str = "shared", scope: str = "user", dry_run: bool = False) -> None:
    """Publish to the shared skills directory or a named agent."""
    emit(ctx, skills.install(_provider(name), to, scope, dry_run))


@app.command()
def rm(
    ctx: typer.Context,
    name: str,
    agent: str = typer.Option("shared", "--from", "--to"),
    scope: str = "user",
    dry_run: bool = False,
) -> None:
    """Remove an owned, unmodified skill."""
    emit(ctx, skills.remove(_provider(name), agent, scope, dry_run))


@app.command()
def sync(ctx: typer.Context, name: str | None = None, dry_run: bool = False) -> None:
    """Refresh installed skills in the current user or project scope."""
    names = [name] if name else sorted({r["provider"] for r in skills.list_skills(load_catalog())})
    emit(ctx, [diff for key in names for diff in skills.sync(_provider(key), dry_run=dry_run)])
