# this_file: src/clitwy/migrate/credentials.py
"""Copy reviewed legacy bindings while retaining the source for 2.x consumers."""

from keyring.errors import KeyringError

from clitwy.core.catalog import load_catalog
from clitwy.core.models import Profile, SecretRef
from clitwy.credentials import binding_variables, explicit_keys, oauth_client_variables, saved_values
from clitwy.mcp.config import auth_variables, presets
from clitwy.openapi._catalog import providers
from clitwy.secrets import profiles
from clitwy.secrets.store import KeyringStore


def _bindings() -> dict[str, set[str]]:
    """Only bundled endpoints may inherit implicit legacy keys."""
    bindings = {}
    mcp, openapi = presets(), providers()
    for provider in load_catalog(include_user=False).values():
        name = provider.name
        if provider.backend == "mcp" and name in mcp:
            preset = mcp[name]
            keys = set(oauth_client_variables(name, preset).values())
            if preset.get("auth_mode") == "key":
                keys.update(auth_variables(preset))
            bindings[provider.id] = keys
        elif provider.backend == "openapi" and name in openapi and openapi[name][0].base:
            bindings[provider.id] = binding_variables(openapi[name][0].auth)
    return bindings


def dotenv_overrides(profile: Profile) -> dict[str, str]:
    """Preserve 2.x precedence only for reviewed, canonical default references."""
    keys = {
        key
        for key in _bindings().get(profile.provider_id, set())
        if profile.env.get(key) == SecretRef(path=f"clitwy/{profile.provider_id}/default/{key}")
    }
    if not keys:
        return {}
    values = explicit_keys()
    return {key: values[key] for key in keys & values.keys()}


def import_credentials(*, dry_run: bool) -> tuple[list[str], list[str]]:
    """Called under the migration lock. Preview never opens a keyring."""
    values = saved_values()
    imported, conflicts = [], []
    global_env = profiles.get_env()
    store = None
    for provider_id, names in _bindings().items():
        if not (keys := names & values.keys()):
            continue
        profile = profiles.get_profile(provider_id, "default")
        changed = False
        for key in sorted(keys):
            ref = SecretRef(path=f"clitwy/{provider_id}/default/{key}")
            if profile.env.get(key, global_env.get(key, ref)) != ref:
                conflicts.append(ref.path)
                continue
            if dry_run:
                if key not in profile.env:
                    imported.append(ref.path)
                continue
            try:
                store = store or KeyringStore()
                existing = store.get(ref)
                if existing is None:
                    store.set(ref, values[key])
                elif existing != values[key]:
                    conflicts.append(ref.path)
                    continue
                elif key in profile.env:
                    continue
            except (KeyringError, OSError, RuntimeError, ValueError):
                raise ValueError(f"Cannot import {ref.path}. Check secret storage and the saved value.") from None
            profile.env[key] = ref
            changed = True
            imported.append(ref.path)
        if changed:
            profiles.save_profile(profile)
    return sorted(imported), sorted(conflicts)
