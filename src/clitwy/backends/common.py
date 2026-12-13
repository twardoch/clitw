# this_file: src/clitwy/backends/common.py
"""Operations shared by the mcp2cli backends and the two legacy launcher formats."""

import subprocess
import sys
from collections.abc import Callable
from importlib.resources import files
from importlib.util import find_spec
from pathlib import Path

from pydantic import TypeAdapter

from clitwy.core import procs
from clitwy.core.errors import ClitwyError, NotInstalled, PrereqMissing, Unconfigured
from clitwy.core.jobs import JobRegistry
from clitwy.core.models import (
    AuthState,
    InstallState,
    Job,
    JobEvent,
    Options,
    Profile,
    Provider,
    RunResult,
    RuntimeReport,
    ServeSpec,
    SkillDoc,
)
from clitwy.core.paths import registry_dir
from clitwy.core.registry import binding_path, install_lock, records, uninstalled_names, write
from clitwy.paths import provider_argv, provider_path
from clitwy.secrets.profiles import resolve_env


def launcher(provider: Provider) -> str:
    from clitwy.openapi.state import NAME

    name = provider.launchers[0] if provider.launchers else provider.name
    if not NAME.fullmatch(name):
        raise ValueError("Invalid launcher name")
    return name


def job(kind: str, provider: Provider, operation: Callable[[], int | None]) -> Job:
    registry = JobRegistry()
    task = registry.create(kind, provider.id)
    try:
        code = operation() or 0
        message = "" if code == 0 else f"{kind} failed (exit {code})"
    except (OSError, ValueError, TypeError, ClitwyError, subprocess.SubprocessError, SystemExit) as exc:
        # CLI errors can contain private settings. Keep the durable log free of raw exceptions.
        message = f"{kind} failed ({type(exc).__name__})"
    registry.emit(task.id, JobEvent(kind="result", message=message, data={"ok": not message}))
    return registry.get(task.id)


class ManagedBackend:
    id: str

    def available(self) -> RuntimeReport:
        return RuntimeReport(available=find_spec("mcp2cli") is not None)

    def catalog_import(self, pin: str) -> list[Provider]:
        data = files("clitwy").joinpath(f"catalog/sources/{self.id}.json").read_bytes()
        rows = TypeAdapter(list[Provider]).validate_json(data)
        if any(pin and pin not in (p.source.commit, p.source.version) for p in rows):
            raise ValueError("Catalog source pin mismatch")
        return rows

    def status(self, provider: Provider, profile: Profile) -> InstallState:
        name = launcher(provider)
        row = records(binding_path(self.id)).get(name)
        if not row or name in uninstalled_names() or not provider_path(name).is_file():
            return InstallState(installed=False)
        if self.id == "mcp":
            from clitwy.mcp.install import owned

            meta = row.get("clitw_mcp", {})
            installed = not meta.get("hold") and owned(name, row, provider_path(name))
            version = meta.get("pin")
        else:
            from clitwy.openapi.upgrade import intact

            installed = intact(name, row)
            version = Path(row["source"]).stem
        return InstallState(installed=installed, version=version if installed else None)

    def uninstall(self, provider: Provider, opts: Options) -> Job:
        from clitwy.uninstall import remove

        def uninstall() -> None:
            name = launcher(provider)
            if name not in records(binding_path(self.id)):
                raise NotInstalled(provider.id)
            remove(name)

        return job("uninstall", provider, uninstall)

    def run(self, provider: Provider, profile: Profile, argv: list[str], *, capture: bool) -> RunResult:
        if not self.status(provider, profile).installed:
            raise NotInstalled(provider.id)
        env, secrets = resolve_env(provider, profile)
        env.update(CLITWY_PROFILE=profile.name, CLITWY_PROVIDER_ID=provider.id)
        result = procs.run([*self.command(provider), *argv], env=env, redact=secrets, check=False)
        if not capture:
            sys.stdout.write(result.stdout)
            sys.stderr.write(result.stderr)
        return result

    def command(self, provider: Provider) -> list[str]:
        return provider_argv(launcher(provider))

    def serve_command(self, provider: Provider, profile: Profile) -> ServeSpec:
        raise Unconfigured(f"{provider.id} does not expose an MCP server")

    def skill(self, provider: Provider) -> SkillDoc:
        text = f"# {provider.name}\n\n{provider.description}\n"
        if provider.launchers:
            text += f"\nList commands with `{launcher(provider)} --list --compact`.\n"
        if provider.docs:
            text += f"\n[Documentation]({provider.docs})\n"
        return SkillDoc(name=provider.name, markdown=text)

    def auth_status(self, provider: Provider, profile: Profile) -> AuthState:
        return AuthState(state="none")

    def auth_login(self, provider: Provider, profile: Profile, opts: Options) -> Job:
        raise Unconfigured(f"{provider.id} does not manage interactive credentials")

    auth_logout = auth_refresh = auth_login


class PinnedBackend(ManagedBackend):
    """Keep local commands and GraphQL endpoints pinned without generating wrappers."""

    pin: Callable[[Provider], str]

    def status(self, provider: Provider, profile: Profile) -> InstallState:
        pin = records(registry_dir() / f"{self.id}.json").get(provider.id)
        try:
            return InstallState(installed=pin == self.pin(provider), version=pin)
        except PrereqMissing:
            return InstallState(installed=False)

    def _register(self, provider: Provider, kind: str) -> Job:
        def update() -> None:
            path = registry_dir() / f"{self.id}.json"
            with install_lock():
                rows = records(path)
                if kind != "install" and provider.id not in rows:
                    raise NotInstalled(provider.id)
                if kind == "uninstall":
                    del rows[provider.id]
                else:
                    rows[provider.id] = self.pin(provider)
                write(path, rows)

        return job(kind, provider, update)

    def install(self, provider: Provider, opts: Options) -> Job:
        return self._register(provider, "install")

    def upgrade(self, provider: Provider, opts: Options) -> Job:
        return self._register(provider, "upgrade")

    def uninstall(self, provider: Provider, opts: Options) -> Job:
        return self._register(provider, "uninstall")
