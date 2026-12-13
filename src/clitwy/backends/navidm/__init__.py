# this_file: src/clitwy/backends/navidm/__init__.py
"""CLI and MCP launchers for pinned thenavidm connectors."""

import json
import re
import sys

import httpx

from clitwy.backends.common import ManagedBackend
from clitwy.core import procs
from clitwy.core.errors import NotInstalled, Unconfigured
from clitwy.core.models import (
    AuthState,
    InstallState,
    Job,
    NpmInstall,
    Options,
    Profile,
    Provider,
    RunResult,
    RuntimeReport,
    ServeSpec,
    SkillDoc,
)
from clitwy.runtimes import node
from clitwy.secrets.profiles import resolve_env

from .auth import login, logout
from .install import binary, change, installed, receipt, require, version


def _environment(p: Provider, profile: Profile) -> tuple[dict[str, str], list[str]]:
    env, secrets = resolve_env(p, profile)
    # A connector can print a single credential extracted from a JSON account list.
    for secret in secrets.copy():
        if not secret.lstrip().startswith(("[", "{")):
            continue
        try:
            values = [json.loads(secret)]
        except ValueError:
            continue
        while values:
            item = values.pop()
            if isinstance(item, str):
                secrets.append(item)
            elif isinstance(item, (dict, list)):
                values.extend(item.values() if isinstance(item, dict) else item)
    return env, secrets


def _command(p: Provider, kind: str) -> list[str]:
    if kind not in p.kind:
        raise Unconfigured(f"{p.id} does not expose {kind}")
    require(p)
    name = next((b for b in p.launchers if b.endswith("-" + kind)), p.launchers[0])
    row = receipt(p)
    if row and row["mode"] != "npx":
        if not installed(p, row):
            raise NotInstalled(f"Reinstall {p.id} to restore its pinned version")
        return [str(binary(row, name))]
    if not isinstance(p.install, NpmInstall) or p.health.get("source_build") or p.id == "navidm:whatsapp":
        raise NotInstalled(f"Run clitwy install {p.id} first")
    return ["npx", "-y", "-p", f"{p.install.package}@{p.install.version}", name]


class NavidmBackend(ManagedBackend):
    id = "navidm"

    def available(self) -> RuntimeReport:
        return node.detect(self.id)

    def install(self, provider: Provider, opts: Options) -> Job:
        return change(provider, opts, "install")

    def upgrade(self, provider: Provider, opts: Options) -> Job:
        return change(provider, opts, "upgrade")

    def uninstall(self, provider: Provider, opts: Options) -> Job:
        return change(provider, opts, "uninstall")

    def status(self, provider: Provider, profile: Profile) -> InstallState:
        require(provider)
        row = receipt(provider)
        actual = version(row)
        ready = installed(provider, row) and actual == provider.source.version
        health = {"pin": provider.source.version, "matches": ready}
        auth = AuthState(state="unknown")
        if ready and "exit_codes" in provider.health:
            env, secrets = _environment(provider, profile)
            env["npm_config_offline"] = "true"
            result = procs.run([*_command(provider, "cli"), "doctor", "--json"], env=env, redact=secrets, check=False)
            if isinstance(result.data, dict):
                health["doctor"] = result.data
                auth = AuthState(state={4: "unauthenticated", 10: "unconfigured"}.get(result.exit_code, "unknown"))
        return InstallState(installed=ready, version=actual, auth=auth, health=health)

    def run(self, provider: Provider, profile: Profile, argv: list[str], *, capture: bool) -> RunResult:
        env, secrets = _environment(provider, profile)
        args = [*_command(provider, "cli"), *argv]
        if "exit_codes" in provider.health and "--agent" not in argv:
            args.append("--agent")
        result = procs.run(args, env=env, redact=secrets)
        if not capture:
            sys.stdout.write(result.stdout)
            sys.stderr.write(result.stderr)
        return result

    def serve_command(self, provider: Provider, profile: Profile) -> ServeSpec:
        command, *args = _command(provider, "mcp")
        key = next((s.name for s in provider.settings if s.name.endswith("_READ_ONLY")), None)
        env, _ = resolve_env(provider, profile)
        return ServeSpec(command=command, args=args, env={key: env.get(key, "1")} if key else {})

    def auth_login(self, provider: Provider, profile: Profile, opts: Options) -> Job:
        return login(provider, profile, opts, _command)

    auth_refresh = auth_login

    def auth_logout(self, provider: Provider, profile: Profile, opts: Options) -> Job:
        return logout(provider, profile)

    def auth_status(self, provider: Provider, profile: Profile) -> AuthState:
        return self.status(provider, profile).auth

    def skill(self, provider: Provider) -> SkillDoc:
        from clitwy.agents.skill_sources import parse

        install = f"clitwy install {provider.id}"
        text = f"---\nname: {provider.name}\ndescription: {json.dumps(provider.description)}\n---\n\n`{install}`\n"
        if provider.skills[0].kind == "url":
            try:
                reply = httpx.get(provider.skills[0].value, timeout=20)
                reply.raise_for_status()
            except httpx.HTTPError:
                raise Unconfigured(f"Could not fetch the pinned skill for {provider.id}") from None
            body = parse(reply.text).markdown.split("---", 2)[2]
            for part in re.split(r"(?m)(?=^#{1,6} )", body):
                if re.search(
                    r"(?im)^#{1,6} .*?(install|setup|before you run)|install claude-code|npm (i|install) |npx |claude mcp add",
                    part,
                ):
                    continue
                text += part
            for launcher in provider.launchers:
                if launcher.endswith("-cli") and not launcher.endswith("-mcp-cli"):
                    text = text.replace(launcher, f"clitwy run {provider.id}")
        else:
            text += (
                "\nUse the MCP server in read-only mode. Link the device with `clitwy auth login navidm:whatsapp`.\n"
            )
        return parse(text)
