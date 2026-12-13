# this_file: src/clitwy/services/auth_service.py
"""Route profile-specific authentication to the provider's registered backend."""

from clitwy.backends.base import Backend, BackendRegistry
from clitwy.core.models import AuthState, Job, Options, Profile, Provider


def _backend(provider: Provider, profile: Profile, registry: BackendRegistry) -> Backend:
    if profile.provider_id != provider.id:
        raise ValueError("Profile belongs to another provider")
    return registry.get(provider.backend)


def login(provider: Provider, profile: Profile, opts: Options, *, registry: BackendRegistry) -> Job:
    return _backend(provider, profile, registry).auth_login(provider, profile, opts)


def logout(provider: Provider, profile: Profile, opts: Options, *, registry: BackendRegistry) -> Job:
    return _backend(provider, profile, registry).auth_logout(provider, profile, opts)


def refresh(provider: Provider, profile: Profile, opts: Options, *, registry: BackendRegistry) -> Job:
    return _backend(provider, profile, registry).auth_refresh(provider, profile, opts)


def status(provider: Provider, profile: Profile, *, registry: BackendRegistry) -> AuthState:
    return _backend(provider, profile, registry).auth_status(provider, profile)
