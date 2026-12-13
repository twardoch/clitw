# this_file: src/clitwy/cli/output.py
"""Keep machine output on stdout and progress on stderr."""

import json

import typer
from rich.console import Console

from clitwy.core.models import Job, Record


def emit(ctx: typer.Context, value: object) -> None:
    if isinstance(value, Record):
        value = value.model_dump(mode="json")
    text = json.dumps(value, indent=2, ensure_ascii=False)
    if ctx.obj.get("md"):
        text = f"```json\n{text}\n```"
    typer.echo(text)


def show_job(ctx: typer.Context, job: Job) -> None:
    if ctx.obj.get("json") or ctx.obj.get("md"):
        emit(ctx, job)
    else:
        console = Console(stderr=True, markup=False)
        for event in job.events:
            if event.message:
                console.print(event.message)
            if isinstance(event.data, dict) and "commands" in event.data:
                emit(ctx, event.data["commands"])
        console.print(f"{job.kind} {job.provider_id} {job.state}")
    if job.state != "succeeded":
        raise typer.Exit(1)
