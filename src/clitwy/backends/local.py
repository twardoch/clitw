# this_file: src/clitwy/backends/local.py
"""Register a local command without copying or deleting its executable."""

import hashlib
import json
import shlex
import shutil
import sys
from pathlib import Path

from clitwy.core.errors import NotInstalled, PrereqMissing, Unconfigured
from clitwy.core.models import Profile, Provider, RunResult, ServeSpec

from .common import PinnedBackend


def _argv(provider: Provider) -> list[str]:
    spec = provider.install
    if spec.backend not in {"mcp", "local"} or not spec.command or not (path := shutil.which(spec.command)):
        raise PrereqMissing("Expected an executable local command")
    return [str(Path(path).absolute()), *spec.args]


def _pin(provider: Provider) -> str:
    payload = json.dumps([sorted(provider.kind), _argv(provider)])
    return hashlib.sha256(payload.encode()).hexdigest()


class LocalBackend(PinnedBackend):
    id = "local"
    pin = staticmethod(_pin)

    def catalog_import(self, pin: str) -> list[Provider]:
        from clitwy.core.catalog import load_catalog

        return [
            p
            for p in load_catalog().values()
            if p.backend == self.id and (not pin or pin in (p.source.commit, p.source.version))
        ]

    def run(self, provider: Provider, profile: Profile, argv: list[str], *, capture: bool) -> RunResult:
        if "mcp" in provider.kind:
            from clitwy.mcp.runtime import pinned_args

            pinned_args(argv, "anonymous")
        return super().run(provider, profile, argv, capture=capture)

    def serve_command(self, provider: Provider, profile: Profile) -> ServeSpec:
        if profile.provider_id != provider.id:
            raise ValueError("Profile belongs to another provider")
        if "mcp" not in provider.kind:
            raise Unconfigured("A plain CLI has no MCP transport")
        if not self.status(provider, profile).installed:
            raise NotInstalled(provider.id)
        command, *args = _argv(provider)
        return ServeSpec(command=command, args=args)

    def command(self, provider: Provider) -> list[str]:
        argv = _argv(provider)
        if "mcp" in provider.kind:
            return [sys.executable, "-m", "mcp2cli", "--mcp-stdio", shlex.join(argv)]
        return argv
