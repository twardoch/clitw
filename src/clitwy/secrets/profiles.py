# this_file: src/clitwy/secrets/profiles.py
"""Private profile state and ADR-3 environment resolution."""

import json
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pydantic import Field, ValidationError

from clitwy.core.errors import Unconfigured
from clitwy.core.fsutil import atomic
from clitwy.core.models import EnvName, Profile, ProfileName, Provider, ProviderId, Record, SecretRef
from clitwy.core.paths import home
from clitwy.core.registry import install_lock
from clitwy.secrets.envfiles import read_env
from clitwy.secrets.store import KeyringStore, SecretStore, private_json


class _State(Record):
    profiles: dict[ProviderId, dict[ProfileName, Profile]] = Field(default_factory=dict)
    defaults: dict[ProviderId, ProfileName] = Field(default_factory=dict)
    env: dict[EnvName, str] = Field(default_factory=dict)

    def select(self, provider_id: str, name: str | None = None) -> Profile:
        if name is None:
            name = self.defaults.get(provider_id, "default")
        profile = self.profiles.get(provider_id, {}).get(name)
        if profile is None and name == "default":
            return Profile(provider_id=provider_id)
        if not profile or (profile.provider_id, profile.name) != (provider_id, name):
            raise ValueError(f"Unknown profile {provider_id}/{name}")
        return profile


def _validated(data: object) -> _State:
    try:
        state = _State.model_validate(data)
    except ValidationError:
        raise ValueError("Invalid clitwy profile data") from None
    scopes: list[Mapping[str, str | SecretRef]] = [state.env]
    scopes.extend(p.env for entries in state.profiles.values() for p in entries.values())
    if any(isinstance(v, str) and "\0" in v for env in scopes for v in env.values()):
        raise ValueError("Environment values cannot contain NUL")
    return state


def _read() -> _State:
    return _validated(private_json(home() / "profiles.json"))


@contextmanager
def _edit() -> Iterator[_State]:
    with install_lock():
        state = _read()
        yield state
        checked = _validated(state.model_dump(warnings=False))
        atomic(home() / "profiles.json", checked.model_dump_json())


def get_profile(provider_id: str, name: str | None = None) -> Profile:
    return _read().select(provider_id, name)


def list_profiles(provider_id: str) -> tuple[list[str], str]:
    state = _read()
    return sorted({"default", *state.profiles.get(provider_id, {})}), state.select(provider_id).name


def save_profile(profile: Profile, *, create: bool = False) -> None:
    with _edit() as state:
        entries = state.profiles.setdefault(profile.provider_id, {})
        if create and profile.name in entries:
            raise ValueError("Profile already exists")
        entries[profile.name] = profile


def use_profile(provider_id: str, name: str) -> None:
    with _edit() as state:
        state.defaults[provider_id] = state.select(provider_id, name).name


def remove_profile(provider_id: str, name: str) -> None:
    with _edit() as state:
        state.select(provider_id, name)
        state.profiles.get(provider_id, {}).pop(name, None)
        if state.defaults.get(provider_id) == name:
            del state.defaults[provider_id]


def get_env(provider_id: str | None = None, name: str | None = None) -> dict[str, str | SecretRef]:
    state = _read()
    if provider_id is None and name is not None:
        raise ValueError("A named profile requires a provider")
    return state.select(provider_id, name).env if provider_id is not None else dict(state.env)


def update_env(values: Mapping[str, str | None], provider_id: str | None = None, name: str | None = None) -> None:
    with _edit() as state:
        if provider_id is None:
            if name is not None:
                raise ValueError("A named profile requires a provider")
            env: dict[str, str] | dict[str, str | SecretRef] = state.env
        else:
            profile = state.select(provider_id, name)
            state.profiles.setdefault(provider_id, {})[profile.name] = profile
            env = profile.env
        for key, value in values.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value


def resolve_env(
    provider: Provider, profile: Profile, extra_env_file: Path | None = None, *, store: SecretStore | None = None
) -> tuple[dict[str, str], list[str]]:
    """Resolve references only when no higher-priority source supplies the value."""
    if profile.provider_id != provider.id:
        raise ValueError("Profile belongs to another provider")
    defaults = {
        s.name: s.default if isinstance(s.default, str) else json.dumps(s.default)
        for s in provider.settings
        if s.default is not None
    }
    explicit = read_env(extra_env_file) if extra_env_file else {}
    if (
        not extra_env_file
        and profile.name == "default"
        and profile.env
        and (os.getenv("CLITWY_DOTENV") or os.getenv("CLITW_DOTENV"))
    ):
        from clitwy.migrate.credentials import dotenv_overrides

        explicit = dotenv_overrides(profile)
    global_env = _read().env
    merged = {**defaults, **global_env, **profile.env, **explicit, **os.environ}
    sensitive = {s.name for s in provider.settings if s.secret}
    sensitive.update(a.env for a in provider.auth if a.env)
    sensitive.update(global_env.keys() | profile.env.keys() | explicit.keys())
    env: dict[str, str] = {}
    for key, value in merged.items():
        if isinstance(value, SecretRef):
            store = store or KeyringStore()
            secret = store.get(value)
            if secret is None:
                raise Unconfigured(f"Missing secret for {key}")
            value = secret
        env[key] = value
    return env, sorted({env[k] for k in sensitive if env.get(k)}, key=lambda v: (-len(v), v))
