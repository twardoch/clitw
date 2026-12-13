# this_file: src/clitwy/backends/openapi.py
"""Install and re-pin OpenAPI wrappers with the same verified snapshots as the 2.x CLI."""

from hashlib import sha256
from pathlib import Path

from clitwy.core.errors import NotInstalled
from clitwy.core.models import AuthState, InstallState, Job, OpenAPIInstall, Options, Profile, Provider
from clitwy.credentials import available_keys, binding_variables, reviewed_openapi
from clitwy.migrate.upgrade import intact
from clitwy.openapi._catalog import Tool, providers
from clitwy.openapi.install import install_one
from clitwy.openapi.install import main as cli_install
from clitwy.openapi.probe import main as cli_try
from clitwy.openapi.state import receipt_hash, registry, valid_url
from clitwy.paths import uninstalled_names
from clitwy.secrets.profiles import resolve_env

from .common import ManagedBackend, job, launcher


def _receipt(provider: Provider, *, upgrading: bool = False) -> dict | None:
    """Legacy receipts without a schema origin can only prove a reviewed default."""
    name = launcher(provider)
    entry = registry().get(name)
    spec = provider.install
    if not entry or not isinstance(spec, OpenAPIInstall) or name in uninstalled_names():
        return None
    preset = providers().get(name)
    origin = entry.get("spec_sha256")
    tenant = preset and not preset[0].base
    if entry.get("auth") != spec.auth or ((not tenant or spec.base) and entry.get("base_url") != spec.base):
        return None
    if not upgrading and origin is not None and origin != sha256(spec.spec.encode()).hexdigest():
        return None
    if preset:
        if not (
            provider.id == f"openapi:{name[4:].rsplit('-', 1)[0]}"
            and entry.get("provider_id") in (None, provider.id)
            and preset[0].source == spec.spec
            and entry.get("preset") is True
        ):
            return None
        if tenant:
            if (
                not origin
                or entry.get("provider_id") != provider.id
                or spec.auth
                or not valid_url(entry["base_url"], base=True)
            ):
                return None
        elif not reviewed_openapi(name, entry):
            return None
    elif origin is None or entry.get("provider_id") != provider.id:
        return None
    return entry if intact(name, entry) else None


class OpenAPIBackend(ManagedBackend):
    id = "openapi"
    cli_install = staticmethod(cli_install)
    cli_try = staticmethod(cli_try)

    def status(self, provider: Provider, profile: Profile) -> InstallState:
        entry = _receipt(provider)
        return InstallState(installed=bool(entry), version=Path(entry["source"]).stem if entry else None)

    def _launch_env(self, provider: Provider, profile: Profile) -> dict[str, str]:
        # Resolve 2.x launchers before hashing the receipt their migration updates.
        self.command(provider)
        if not (entry := _receipt(provider)):
            raise NotInstalled(provider.id)
        return {"CLITWY_OPENAPI_RECEIPT": receipt_hash(entry)}

    def _publish(self, provider: Provider, opts: Options, kind: str) -> Job:
        def publish() -> int:
            spec = provider.install
            if not isinstance(spec, OpenAPIInstall):
                raise TypeError("Expected an OpenAPI provider")
            name = launcher(provider)
            preset = providers().get(name)
            base, auth = spec.base, spec.auth
            if kind == "upgrade":
                if not (entry := _receipt(provider, upgrading=True)):
                    raise NotInstalled(provider.id)
                base = entry["base_url"]
            elif preset and not preset[0].base and not base:
                base = opts.get("base_url")
                if not isinstance(base, str):
                    raise TypeError("Expected an API destination")
            if opts.get("base_url", base) != base:
                raise ValueError("Declare the API destination in the provider")
            if preset and (
                provider.id != f"openapi:{name[4:].rsplit('-', 1)[0]}"
                or (spec.spec, auth) != (preset[0].source, preset[0].auth)
                or (preset[0].base and base != preset[0].base)
            ):
                raise ValueError("Bundled provider mismatch")
            tool = Tool(name, spec.spec, base, auth, provider.description, provider.id)
            _, published = install_one(tool, preset=bool(preset))
            return 0 if published else 1

        return job(kind, provider, publish)

    def install(self, provider: Provider, opts: Options) -> Job:
        return self._publish(provider, opts, "install")

    def upgrade(self, provider: Provider, opts: Options) -> Job:
        return self._publish(provider, opts, "upgrade")

    def auth_status(self, provider: Provider, profile: Profile) -> AuthState:
        name = launcher(provider)
        if not (entry := _receipt(provider)):
            return AuthState(state="unconfigured")
        variables = binding_variables(entry["auth"])
        if not variables:
            return AuthState(state="none")
        env, _ = resolve_env(provider, profile)
        if reviewed_openapi(name, entry):
            env = {**available_keys(), **env}
        return AuthState(state="unknown" if all(env.get(key) for key in variables) else "unconfigured")
