# this_file: src/clitwy/backends/opencli/__init__.py
"""CLI-only site adapters sharing the pinned npm OpenCLI runtime."""

import json
import os
import sys
from pathlib import Path

import yaml

from clitwy.backends.common import ManagedBackend, job
from clitwy.core.errors import NotInstalled, Unconfigured, WriteBlocked
from clitwy.core.models import (
    AuthState,
    InstallState,
    Job,
    Options,
    Profile,
    Provider,
    RunResult,
    RuntimeReport,
    SkillDoc,
)
from clitwy.core.registry import records, registry_dir
from clitwy.runtimes import chrome, node
from clitwy.secrets.profiles import resolve_env

from . import runtime


def installed(provider: Provider, row: dict) -> bool:
    """Check the recorded npm package without executing npm, OpenCLI or its plugins."""
    if provider.backend != "opencli" or not runtime.valid_receipt(row):
        return False
    if row["version"] != runtime.PIN["version"] or provider.source.version != row["version"]:
        return False
    script = runtime.entry(row["prefix"])
    try:
        if not script.is_file():
            return False
        package = json.loads((script.parents[2] / "package.json").read_bytes())
    except (OSError, ValueError):
        return False
    return (
        isinstance(package, dict)
        and package.get("name") == runtime.PIN["npm"]
        and package.get("version") == row["version"]
    )


class OpenCLIBackend(ManagedBackend):
    id = "opencli"
    setup_extension = staticmethod(runtime.setup_extension)

    def available(self) -> RuntimeReport:
        report = node.detect("opencli")
        report.details["browsers"] = list(chrome.detect())
        return report

    def install(self, provider: Provider, opts: Options) -> Job:
        return job("install", provider, lambda: runtime.change(provider, "install"))

    def upgrade(self, provider: Provider, opts: Options) -> Job:
        return job("upgrade", provider, lambda: runtime.change(provider, "upgrade"))

    def uninstall(self, provider: Provider, opts: Options) -> Job:
        return job("uninstall", provider, lambda: runtime.change(provider, "uninstall"))

    def status(self, provider: Provider, profile: Profile) -> InstallState:
        config = Path(os.getenv("OPENCLI_CONFIG_DIR") or Path.home() / ".opencli")
        plugins = sorted(records(config / "plugins.lock.json"))
        try:
            health = runtime.doctor()
        except NotInstalled:
            return InstallState(installed=False, health={"plugins": plugins})
        version = health.get("cliVersion")
        health.update(
            plugins=plugins,
            port19825=runtime.port_owner(health.get("daemonRunning", False)),
            versionMismatch=version != runtime.PIN["version"],
            adapters=runtime.additions(self.catalog_import(""), plugins),
        )
        row = records(registry_dir() / "opencli.json").get(provider.id)
        return InstallState(
            installed=installed(provider, row) and version == row["version"], version=version, health=health
        )

    def _invoke(self, provider: Provider, profile: Profile, args: list[str], timeout: float = 30) -> RunResult:
        env, secrets = resolve_env(provider, profile)
        selected = profile.opencli_profile or (profile.name if profile.name != "default" else None)
        flags = ["--profile", selected] if selected else []
        return runtime.invoke([*flags, *args, "-f", "json"], env=env, redact=secrets, timeout=timeout)

    def auth_status(self, provider: Provider, profile: Profile) -> AuthState:
        if provider.auth and all(method.kind == "none" for method in provider.auth):
            return AuthState(state="none")
        site = provider.install.site
        rows = self._invoke(provider, profile, ["auth", "status", "--site", site]).data
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise Unconfigured("Invalid OpenCLI auth status")
        status = next((r.get("status") for r in rows if r.get("site") == site), None)
        states = {"logged_in": "authenticated", "not_logged_in": "unauthenticated"}
        return AuthState(state=states.get(status, "unknown"))

    def auth_login(self, provider: Provider, profile: Profile, opts: Options) -> Job:
        if not any(c["name"] == "login" for c in provider.install.commands):
            raise Unconfigured("This site does not provide an OpenCLI login command")

        def login() -> int:
            return self._invoke(provider, profile, [provider.install.site, "login"], timeout=330).exit_code

        return job("login", provider, login)

    def run(self, provider: Provider, profile: Profile, argv: list[str], *, capture: bool) -> RunResult:
        access = {c["name"]: c["access"] for c in provider.install.commands}
        if not argv or argv[0].startswith("-") or argv[0] not in access:
            raise WriteBlocked("Unknown OpenCLI command")
        if profile.options.get("allow_write") is not True:
            if access[argv[0]] != "read":
                raise WriteBlocked("OpenCLI write requires --allow-write")
            # User adapters may override a built-in read with a write.
            live = self._invoke(provider, profile, [provider.install.site, argv[0], "--help"]).data
            if not isinstance(live, dict) or live.get("access") != "read":
                raise WriteBlocked("OpenCLI runtime access is not read-only. Use --allow-write to permit it.")
        result = self._invoke(provider, profile, [provider.install.site, *argv])
        if not capture:
            sys.stdout.write(result.stdout)
            sys.stderr.write(result.stderr)
        return result

    def plugin(self, action: str, args: list[str]) -> RunResult:
        actions = {"install": "install", "ls": "list", "rm": "uninstall", "update": "update"}
        if action not in actions:
            raise Unconfigured("Expected install, ls, rm or update")
        if action == "install" and args and Path(args[0]).is_dir():
            args = [Path(args[0]).resolve().as_uri(), *args[1:]]
        return runtime.invoke(["plugin", actions[action], *args], timeout=180)

    def upstream_skill(self, name: str) -> SkillDoc:
        data = runtime.invoke(["skills", "read", name, "-f", "json"]).data
        if not isinstance(data, dict) or data.get("skill") != name or not isinstance(data.get("content"), str):
            raise Unconfigured("Invalid OpenCLI skill response")
        return SkillDoc(name=name, markdown=data["content"])

    def skill(self, provider: Provider) -> SkillDoc:
        front = yaml.safe_dump({"name": provider.name, "description": provider.description})
        body = [f"---\n{front}---\n", f"# {provider.name}", ""]
        if any(m.kind == "browser_session" for m in provider.auth):
            body.append("Sign in to the site in the selected Chrome profile with the OpenCLI extension.\n")
        body.append("Use --allow-write only for an intentional change.\n")
        for command in provider.install.commands:
            body.append(f"- `clitwy run {provider.id} {command['name']}` ({command['access']})")
        return SkillDoc(name=provider.name, markdown="\n".join(body) + "\n")
