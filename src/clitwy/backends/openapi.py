# this_file: src/clitwy/backends/openapi.py
"""Install and re-pin OpenAPI wrappers with the same verified snapshots as the 2.x CLI."""

from clitwy.core.errors import NotInstalled
from clitwy.core.models import AuthState, Job, OpenAPIInstall, Options, Profile, Provider
from clitwy.credentials import available_keys, binding_variables, reviewed_openapi
from clitwy.openapi._catalog import Tool, providers
from clitwy.openapi.install import install_one
from clitwy.openapi.install import main as cli_install
from clitwy.openapi.probe import main as cli_try
from clitwy.openapi.state import registry
from clitwy.secrets.profiles import resolve_env

from .common import ManagedBackend, job, launcher


class OpenAPIBackend(ManagedBackend):
    id = "openapi"
    cli_install = staticmethod(cli_install)
    cli_try = staticmethod(cli_try)

    def _publish(self, provider: Provider, opts: Options, kind: str) -> Job:
        def publish() -> int:
            spec = provider.install
            if not isinstance(spec, OpenAPIInstall):
                raise TypeError("Expected an OpenAPI provider")
            name = launcher(provider)
            preset = providers().get(name)
            base, auth = spec.base, spec.auth
            if kind == "upgrade":
                entry = registry().get(name)
                if not entry or not self.status(provider, Profile(provider_id=provider.id)).installed:
                    raise NotInstalled(provider.id)
                if preset and not entry.get("preset"):
                    raise ValueError("Existing installation uses a custom schema")
                base, auth = entry["base_url"], entry["auth"]
            if "base_url" in opts:
                prior, base = base, opts["base_url"]
                if not isinstance(base, str):
                    raise ValueError("Invalid API destination")
                if base.rstrip("/") != prior.rstrip("/"):
                    auth = ""
            tool = Tool(name, spec.spec, base, auth, provider.description)
            _, published = install_one(tool, preset=bool(preset and preset[0].source == spec.spec))
            return 0 if published else 1

        return job(kind, provider, publish)

    def install(self, provider: Provider, opts: Options) -> Job:
        return self._publish(provider, opts, "install")

    def upgrade(self, provider: Provider, opts: Options) -> Job:
        return self._publish(provider, opts, "upgrade")

    def auth_status(self, provider: Provider, profile: Profile) -> AuthState:
        name = launcher(provider)
        entry = registry().get(name)
        if not entry:
            return AuthState(state="unconfigured")
        variables = binding_variables(entry["auth"])
        if not variables:
            return AuthState(state="none")
        env, _ = resolve_env(provider, profile)
        if reviewed_openapi(name, entry):
            env = {**available_keys(), **env}
        return AuthState(state="unknown" if all(env.get(key) for key in variables) else "unconfigured")
