# this_file: src/clitwy/backends/mcp.py
"""Manage pinned MCP bindings using the existing launcher and discovery implementations."""

import json
import sys
from pathlib import Path

from clitwy.core.errors import NotInstalled, Unconfigured
from clitwy.core.fsutil import atomic
from clitwy.core.models import (
    AuthState,
    InstallState,
    Job,
    MCPInstall,
    Options,
    Profile,
    Provider,
    RunResult,
    ServeSpec,
)
from clitwy.core.paths import home
from clitwy.core.registry import install_lock
from clitwy.credentials import available_keys, cli_keys
from clitwy.mcp import login
from clitwy.mcp.config import auth_variables, connection_pin, digest, endpoint, presets, read_config
from clitwy.mcp.install import cli_install, install
from clitwy.mcp.probe import cli_try
from clitwy.secrets import oauth
from clitwy.secrets.profiles import resolve_env

from .common import ManagedBackend, job, launcher
from .local import LocalBackend


def _spec(provider: Provider) -> MCPInstall:
    if not isinstance(provider.install, MCPInstall):
        raise TypeError("Expected an MCP provider")
    return provider.install


def _config(provider: Provider) -> tuple[Path, str]:
    row = _spec(provider).model_dump(exclude_none=True, exclude={"backend", "command", "args"})
    row["name"] = launcher(provider).removeprefix("mcx-").rsplit("-mcp", 1)[0]
    return home() / "mcp" / digest(provider.id) / "current.json", json.dumps({"mcpServers": [row]})


def _pin(provider: Provider) -> str:
    return connection_pin(*endpoint(_spec(provider).model_dump(exclude_none=True), {}))


def _publish(provider: Provider) -> int:
    name = launcher(provider)
    spec = _spec(provider)
    if preset := presets().get(name):
        if preset["url"] != spec.url:
            raise ValueError("Bundled provider endpoint mismatch")
        return install("catalog", [name], quiet=True)

    config, data = _config(provider)
    with install_lock():
        previous = config.read_bytes() if config.is_file() else None
        atomic(config.with_name(f"{digest(data)}.json"), data)
        atomic(config, data)
        success = False
        try:
            if name not in read_config(str(config))[1]:
                raise ValueError("MCP name does not match the auth method")
            success = install(str(config), [name], quiet=True) == 0
            return int(not success)
        finally:
            if not success:
                if previous is None:
                    config.unlink(missing_ok=True)
                else:
                    atomic(config, previous)


class MCPBackend(ManagedBackend):
    id = "mcp"
    cli_install = staticmethod(cli_install)
    cli_try = staticmethod(cli_try)

    def install(self, provider: Provider, opts: Options) -> Job:
        if _spec(provider).command:
            return LocalBackend().install(provider, opts)
        return job("install", provider, lambda: _publish(provider))

    def upgrade(self, provider: Provider, opts: Options) -> Job:
        if _spec(provider).command:
            return LocalBackend().upgrade(provider, opts)

        installed = super().status

        def upgrade() -> int:
            if not installed(provider, Profile(provider_id=provider.id)).installed:
                raise NotInstalled(provider.id)
            return _publish(provider)

        return job("upgrade", provider, upgrade)

    def status(self, provider: Provider, profile: Profile) -> InstallState:
        if _spec(provider).command:
            return LocalBackend().status(provider, profile)
        current = super().status(provider, profile)
        if not current.installed:
            return current
        try:
            expected = _pin(provider)
            if launcher(provider) not in presets():
                path, data = _config(provider)
                if path.read_text(encoding="utf-8") != data:
                    return InstallState(installed=False)
        except (OSError, ValueError):
            return InstallState(installed=False)
        return current if current.version == expected else InstallState(installed=False)

    def uninstall(self, provider: Provider, opts: Options) -> Job:
        if _spec(provider).command:
            return LocalBackend().uninstall(provider, opts)
        return super().uninstall(provider, opts)

    def run(self, provider: Provider, profile: Profile, argv: list[str], *, capture: bool) -> RunResult:
        if _spec(provider).command:
            return LocalBackend().run(provider, profile, argv, capture=capture)
        return super().run(provider, profile, argv, capture=capture)

    def command(self, provider: Provider) -> list[str]:
        # Bind the child to this request even if an upgrade replaces the launcher after status().
        name = launcher(provider)
        source = "catalog"
        if name not in presets():
            path, data = _config(provider)
            source = str(path.with_name(f"{digest(data)}.json"))
        return [sys.executable, "-m", "clitwy.mcp.runtime", str(home()), source, name, _pin(provider)]

    def serve_command(self, provider: Provider, profile: Profile) -> ServeSpec:
        if profile.provider_id != provider.id:
            raise ValueError("Profile belongs to another provider")
        if _spec(provider).command:
            return LocalBackend().serve_command(provider, profile)
        return ServeSpec(command="clitwy", args=["serve", provider.id, "--profile", profile.name])

    def auth_status(self, provider: Provider, profile: Profile) -> AuthState:
        spec = _spec(provider)
        if profile.provider_id != provider.id:
            raise ValueError("Profile belongs to another provider")
        if spec.auth_mode == "oauth" and spec.url:
            return oauth.status(spec.url, profile)
        keys = auth_variables(spec.model_dump())
        if keys:
            env, _ = resolve_env(provider, profile)
            if presets().get(launcher(provider), {}).get("url") == spec.url:
                env = {**available_keys(), **env}
            return AuthState(state="unknown" if all(env.get(key) for key in keys) else "unconfigured")
        return AuthState(state="unconfigured" if spec.auth_mode == "key" else "none")

    def auth_login(self, provider: Provider, profile: Profile, opts: Options) -> Job:
        def authorize() -> int:
            if profile.provider_id != provider.id:
                raise ValueError("Profile belongs to another provider")
            name = launcher(provider)
            if _spec(provider).auth_mode == "key":
                if self.auth_status(provider, profile).state == "unconfigured" and profile.name == "default":
                    cli_keys([name])
                return int(self.auth_status(provider, profile).state == "unconfigured")
            for binding in login.packaged_bindings(profile, provider):
                if binding.name == name and not binding.skip and binding.url == _spec(provider).url:
                    completed = login.login(binding)
                    grant = login.saved_grant(binding)
                    if not completed and not grant:
                        return 1
                    verified = login.verify_access(binding, 30, consented=True)
                    return int(not (verified.works and (grant or binding.url in login.PROTECTED_READS)))
            raise Unconfigured("No eligible OAuth binding")

        return job("auth_login", provider, authorize)

    def _oauth_url(self, provider: Provider, profile: Profile) -> str:
        spec = _spec(provider)
        if spec.auth_mode != "oauth" or not spec.url or profile.provider_id != provider.id:
            raise Unconfigured("Expected a matching OAuth profile")
        return spec.url

    def auth_logout(self, provider: Provider, profile: Profile, opts: Options) -> Job:
        return job("auth_logout", provider, lambda: oauth.logout(self._oauth_url(provider, profile), profile))

    def auth_refresh(self, provider: Provider, profile: Profile, opts: Options) -> Job:
        return job(
            "auth_refresh",
            provider,
            lambda: int(not oauth.refresh_profile(self._oauth_url(provider, profile), profile)),
        )
