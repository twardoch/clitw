# this_file: src/clitwy/services/profile_service.py
"""CLI and GUI results mask credentials unless explicitly revealed."""

from pathlib import Path

from clitwy.core.models import Profile, Record, SecretRef
from clitwy.secrets import envfiles, profiles
from clitwy.secrets.store import KeyringStore


class SecretResult(Record):
    refs: list[SecretRef]
    value: str | None = None


class ProfileList(Record):
    names: list[str]
    default: str


class EnvResult(Record):
    env: dict[str, str]


class ProfileResult(EnvResult):
    provider_id: str
    name: str
    opencli_profile: str | None


def secret_set(ref: SecretRef, value: str) -> SecretResult:
    KeyringStore().set(ref, value)
    return SecretResult(refs=[ref])


def secret_list(prefix: str = "") -> SecretResult:
    return SecretResult(refs=KeyringStore().list(prefix))


def secret_get(ref: SecretRef, *, reveal: bool = False) -> SecretResult:
    value = KeyringStore().get(ref)
    return SecretResult(refs=[ref], value="****" if value is not None and not reveal else value)


def secret_remove(ref: SecretRef) -> SecretResult:
    KeyringStore().delete(ref)
    return SecretResult(refs=[ref])


def profile_list(provider_id: str) -> ProfileList:
    names, default = profiles.list_profiles(provider_id)
    return ProfileList(names=names, default=default)


def profile_show(provider_id: str, name: str | None = None) -> ProfileResult:
    profile = profiles.get_profile(provider_id, name)
    return ProfileResult(
        provider_id=provider_id,
        name=profile.name,
        opencli_profile=profile.opencli_profile,
        env=envfiles.masked(profile.env),
    )


def profile_add(profile: Profile) -> ProfileResult:
    profiles.save_profile(profile, create=True)
    return profile_show(profile.provider_id, profile.name)


def profile_copy(provider_id: str, source: str, name: str) -> ProfileResult:
    original = profiles.get_profile(provider_id, source)
    return profile_add(Profile.model_validate({**original.model_dump(), "name": name, "oauth_dir": None}))


def profile_remove(provider_id: str, name: str) -> ProfileList:
    profiles.remove_profile(provider_id, name)
    return profile_list(provider_id)


def profile_use(provider_id: str, name: str) -> ProfileList:
    profiles.use_profile(provider_id, name)
    return profile_list(provider_id)


def env_show(provider_id: str | None = None, name: str | None = None) -> EnvResult:
    return EnvResult(env=envfiles.masked(profiles.get_env(provider_id, name)))


def env_set(key: str, value: str, provider_id: str | None = None, name: str | None = None) -> EnvResult:
    profiles.update_env({key: value}, provider_id, name)
    return env_show(provider_id, name)


def env_unset(key: str, provider_id: str | None = None, name: str | None = None) -> EnvResult:
    profiles.update_env({key: None}, provider_id, name)
    return env_show(provider_id, name)


def env_import(path: Path, provider_id: str | None = None, name: str | None = None) -> EnvResult:
    profiles.update_env(envfiles.read_env(path), provider_id, name)
    return env_show(provider_id, name)


def env_export(path: Path, provider_id: str | None = None, name: str | None = None) -> EnvResult:
    """Export literals only. Secret references never become plaintext dotenv entries."""
    values = profiles.get_env(provider_id, name)
    literals = {k: v for k, v in values.items() if isinstance(v, str)}
    envfiles.export_env(path, literals)
    return EnvResult(env=envfiles.masked(literals))
