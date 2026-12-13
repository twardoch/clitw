# this_file: src/clitwy/cli/commands/settings.py
"""Select profiles and manage their environment and secret references."""

from pathlib import Path
from typing import Annotated

import typer

from clitwy.backends import resolve
from clitwy.core.models import Profile, SecretRef
from clitwy.names import UnknownProvider
from clitwy.services import profile_service as service

from ..output import emit

secret = typer.Typer(help="Manage credentials by clitwy/PROVIDER/PROFILE/ENV_NAME reference.")
profile = typer.Typer(help="Manage named provider profiles.")
env = typer.Typer(help="Manage global or profile environment variables.")


@secret.command("set")
def secret_set(ctx: typer.Context, ref: str) -> None:
    key = SecretRef(path=ref)
    emit(ctx, service.secret_set(key, typer.prompt("Secret", hide_input=True, err=True)))


@secret.command("ls")
def secret_list(ctx: typer.Context, prefix: str = "") -> None:
    emit(ctx, service.secret_list(prefix))


@secret.command("get")
def secret_get(ctx: typer.Context, ref: str, reveal: bool = False) -> None:
    emit(ctx, service.secret_get(SecretRef(path=ref), reveal=reveal))


@secret.command("rm")
def secret_remove(ctx: typer.Context, ref: str) -> None:
    emit(ctx, service.secret_remove(SecretRef(path=ref)))


def _provider_id(provider: str) -> str:
    try:
        return resolve(provider).id
    except UnknownProvider:
        if not provider.startswith("opencli:"):
            raise
        from clitwy.backends.opencli import OpenCLIBackend

        site, _ = OpenCLIBackend().plugin_site(provider.removeprefix("opencli:"))
        return site.id


@profile.command("ls")
def profile_list(ctx: typer.Context, provider: str) -> None:
    emit(ctx, service.profile_list(_provider_id(provider)))


@profile.command("add")
def profile_add(ctx: typer.Context, provider: str, name: str, opencli_profile: str | None = None) -> None:
    emit(
        ctx,
        service.profile_add(Profile(provider_id=_provider_id(provider), name=name, opencli_profile=opencli_profile)),
    )


@profile.command("show")
def profile_show(ctx: typer.Context, provider: str, name: str | None = typer.Argument(None)) -> None:
    emit(ctx, service.profile_show(_provider_id(provider), name or ctx.obj["profile"]))


@profile.command("copy")
def profile_copy(ctx: typer.Context, provider: str, source: str, name: str) -> None:
    emit(ctx, service.profile_copy(_provider_id(provider), source, name))


@profile.command("rm")
def profile_remove(ctx: typer.Context, provider: str, name: str) -> None:
    emit(ctx, service.profile_remove(_provider_id(provider), name))


@profile.command("use")
def profile_use(ctx: typer.Context, provider: str, name: str) -> None:
    emit(ctx, service.profile_use(_provider_id(provider), name))


def _scope(ctx: typer.Context, provider: str | None) -> tuple[str | None, str | None]:
    return _provider_id(provider) if provider else None, ctx.obj["profile"]


@env.command("show")
def env_show(ctx: typer.Context, provider: str | None = None) -> None:
    emit(ctx, service.env_show(*_scope(ctx, provider)))


@env.command("set")
def env_set(
    ctx: typer.Context, key: str, value: Annotated[str | None, typer.Argument()] = None, provider: str | None = None
) -> None:
    """Set a variable. Omit VALUE for a hidden prompt."""
    if value is None:
        value = typer.prompt("Value", hide_input=True, err=True)
    emit(ctx, service.env_set(key, value, *_scope(ctx, provider)))


@env.command("unset")
def env_unset(ctx: typer.Context, key: str, provider: str | None = None) -> None:
    emit(ctx, service.env_unset(key, *_scope(ctx, provider)))


@env.command("import")
def env_import(
    ctx: typer.Context, path: Annotated[Path | None, typer.Argument()] = None, provider: str | None = None
) -> None:
    if path is None:
        path = Path(typer.prompt("File to import", err=True))
    emit(ctx, service.env_import(path, *_scope(ctx, provider)))


@env.command("export")
def env_export(
    ctx: typer.Context, path: Annotated[Path | None, typer.Argument()] = None, provider: str | None = None
) -> None:
    if path is None:
        path = Path(typer.prompt("File to export", err=True))
    emit(ctx, service.env_export(path, *_scope(ctx, provider)))
