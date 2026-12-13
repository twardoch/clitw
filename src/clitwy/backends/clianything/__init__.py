# this_file: src/clitwy/backends/clianything/__init__.py
"""CLI-Anything harnesses, public tools and workflow bundles."""

import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import httpx

from clitwy.backends.common import ManagedBackend, job
from clitwy.core import procs
from clitwy.core.errors import NotInstalled, PrereqMissing, Unconfigured
from clitwy.core.jobs import JobRegistry
from clitwy.core.models import (
    AuthState,
    BundleInstall,
    InstallState,
    Job,
    JobEvent,
    ManualInstall,
    Options,
    Profile,
    Provider,
    RunResult,
    RuntimeReport,
    SkillDoc,
)
from clitwy.runtimes import apps, uv
from clitwy.secrets.profiles import resolve_env

from .runtime import PIN, change, command, receipt, supported

RAW = f"https://raw.githubusercontent.com/HKUDS/CLI-Anything/{PIN}/"
RESOURCE = """
import sys
from importlib.resources import files
root = files("cli_anything." + sys.argv[1])
for path in ("skills/SKILL.md", "SKILL.md"):
    resource = root.joinpath(path)
    if resource.is_file():
        print(resource.read_text(encoding="utf-8"), end="")
        break
"""


def _fetch(url: str) -> str:
    try:
        return httpx.get(url, timeout=15).raise_for_status().text
    except httpx.HTTPError as exc:
        raise Unconfigured("Cannot read the pinned CLI-Anything skill") from exc


def _packaged(provider: Provider) -> str:
    row = receipt(provider)
    if row.get("manager") != "uv" or not row["package"].startswith("cli-anything-"):
        return ""
    python = Path(row["path"]).resolve().with_name("python.exe" if os.name == "nt" else "python")
    if not python.is_file():
        return ""
    name = provider.id[4:].replace("-", "_")
    module = {"3mf": "threemf", "iterm2": "iterm2_ctl", "cc_switch": "ccswitch"}.get(name, name)
    result = procs.run([str(python), "-I", "-c", RESOURCE, module], check=False)
    return result.stdout if not result.exit_code else ""


class CLIAnythingBackend(ManagedBackend):
    id = "clianything"

    def available(self) -> RuntimeReport:
        return RuntimeReport(available=bool(uv.detect()))

    def _members(self, provider: Provider) -> list[Provider]:
        if not isinstance(provider.install, BundleInstall):
            return [provider]
        catalog = {p.id: p for p in self.catalog_import(PIN)}
        return [catalog[key] for key in provider.install.members]

    def _change(self, provider: Provider, opts: Options, action: str) -> Job:
        members = self._members(provider)
        if opts.get("dry_run"):
            jobs = JobRegistry()
            plan = jobs.create(action, provider.id)
            commands = [command(p, action) for p in members if not isinstance(p.install, ManualInstall)]
            blocked = [p.id for p in members if isinstance(p.install, ManualInstall) or not supported(p)]
            message = "Blocked members: " + ", ".join(blocked) if blocked else ""
            jobs.emit(
                plan.id, JobEvent(kind="result", message=message, data={"commands": commands, "blocked": blocked})
            )
            return jobs.get(plan.id)
        if isinstance(provider.install, BundleInstall) and action == "uninstall":
            raise Unconfigured("Uninstall individual bundle members to avoid removing shared tools")
        for p in members:
            if not supported(p):
                raise PrereqMissing(f"{p.id} is unavailable on this platform")
            command(p, action)

        def apply() -> None:
            for p in members:
                change(p, action)

        return job(action, provider, apply)

    def install(self, provider: Provider, opts: Options) -> Job:
        return self._change(provider, opts, "install")

    def upgrade(self, provider: Provider, opts: Options) -> Job:
        return self._change(provider, opts, "upgrade")

    def uninstall(self, provider: Provider, opts: Options) -> Job:
        return self._change(provider, opts, "uninstall")

    def status(self, provider: Provider, profile: Profile) -> InstallState:
        if isinstance(provider.install, BundleInstall):
            return InstallState(installed=all(receipt(p) for p in self._members(provider)))
        row = receipt(provider)
        health = {"supported": supported(provider)}
        for requirement in provider.requires:
            if requirement.kind == "app" and requirement.name in apps.APPS:
                health["app"] = asdict(apps.detect(requirement.name))
        if isinstance(provider.install, ManualInstall):
            health["manual"] = provider.install.reason
        return InstallState(
            installed=bool(row), version=row.get("version"), health=health, auth=self.auth_status(provider, profile)
        )

    def auth_status(self, provider: Provider, profile: Profile) -> AuthState:
        if not provider.auth:
            return AuthState(state="none")
        env, _ = resolve_env(provider, profile)
        if all(env.get(a.env) for a in provider.auth):
            return AuthState(state="unknown", message="Credentials configured, unverified")
        return AuthState(state="unconfigured")

    def run(self, provider: Provider, profile: Profile, argv: list[str], *, capture: bool) -> RunResult:
        if not supported(provider):
            raise PrereqMissing(f"{provider.id} is unavailable on this platform")
        if not (row := receipt(provider)):
            raise NotInstalled(provider.id)
        env, secrets = resolve_env(provider, profile)
        binary = row["path"]
        if row["manager"] == "uv" and row["package"].startswith("cli-anything-"):
            if not argv or argv == ["repl"]:
                if capture or not (sys.stdin.isatty() and sys.stdout.isatty()):
                    raise Unconfigured("The REPL requires clitwy run in a terminal")
                return RunResult(exit_code=subprocess.run([binary], env=env, check=False).returncode)
            if argv[0] != "--json":
                argv = ["--json", *argv]
        result = procs.run([binary, *argv], env=env, redact=secrets, check=False)
        if not capture:
            sys.stdout.write(result.stdout)
            sys.stderr.write(result.stderr)
        return result

    def skill(self, provider: Provider) -> SkillDoc:
        for source in provider.skills:
            if source.kind == "command":
                raise Unconfigured(f"Manual skill installation required: {source.value}")
        if text := _packaged(provider):
            return SkillDoc(name=provider.name, markdown=text)
        for source in provider.skills:
            if source.kind == "url" and source.value.startswith(RAW):
                return SkillDoc(name=provider.name, markdown=_fetch(source.value))
        raise Unconfigured(f"No pinned skill for {provider.id}")

    def meta_skill(self) -> SkillDoc:
        return SkillDoc(name="cli-anything", markdown=_fetch(RAW + "cli-hub-meta-skill/SKILL.md"))
