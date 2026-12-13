# this_file: src/clitwy/backends/base.py
"""Backend interface and explicit registration for service dispatch."""

from typing import Protocol, runtime_checkable

from clitwy.core.models import (
    AuthState,
    InstallState,
    Job,
    Options,
    Profile,
    Provider,
    RunResult,
    RuntimeReport,
    ServeSpec,
    SkillDoc,
)


@runtime_checkable
class Backend(Protocol):
    id: str

    def available(self) -> RuntimeReport: ...
    def catalog_import(self, pin: str) -> list[Provider]: ...
    def status(self, provider: Provider, profile: Profile) -> InstallState: ...
    def install(self, provider: Provider, opts: Options) -> Job: ...
    def upgrade(self, provider: Provider, opts: Options) -> Job: ...
    def uninstall(self, provider: Provider, opts: Options) -> Job: ...
    def auth_login(self, provider: Provider, profile: Profile, opts: Options) -> Job: ...
    def auth_logout(self, provider: Provider, profile: Profile, opts: Options) -> Job: ...
    def auth_refresh(self, provider: Provider, profile: Profile, opts: Options) -> Job: ...
    def auth_status(self, provider: Provider, profile: Profile) -> AuthState: ...
    def run(self, provider: Provider, profile: Profile, argv: list[str], *, capture: bool) -> RunResult: ...
    def serve_command(self, provider: Provider, profile: Profile) -> ServeSpec: ...
    def skill(self, provider: Provider) -> SkillDoc | None: ...


class BackendRegistry:
    def __init__(self) -> None:
        self._backends: dict[str, Backend] = {}

    def register(self, backend: Backend) -> None:
        if backend.id in self._backends:
            raise ValueError(f"Duplicate backend: {backend.id}")
        self._backends[backend.id] = backend

    def get(self, backend_id: str) -> Backend:
        return self._backends[backend_id]
