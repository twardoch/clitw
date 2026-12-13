# this_file: src/clitwy/gui/identity.py
"""Select a profile and return only display-safe data and CLI arguments."""

import sys
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from keyring.errors import KeyringError

from clitwy.backends import registry, resolve
from clitwy.core import procs
from clitwy.core.catalog import load_catalog
from clitwy.core.errors import ClitwyError
from clitwy.core.models import Profile, Provider, SecretRef
from clitwy.secrets.profiles import get_profile
from clitwy.services import auth_service
from clitwy.services import profile_service as service


def auth_actions(provider: Provider) -> list[str]:
    actions = ["status"]
    if provider.backend == "mcp" and provider.install.auth_mode == "oauth":
        actions.extend(["login", "refresh", "logout"])
    if provider.backend == "opencli" and any(c["name"] == "login" for c in provider.install.commands):
        actions.append("login")
    if provider.backend == "navidm":
        # Token paste, QR and API key prompts require an interactive terminal.
        if any(a.kind == "oauth" for a in provider.auth) and provider.id not in {
            "navidm:google-photos",
            "navidm:tiktok",
            "navidm:whatsapp",
        }:
            actions.extend(["login", "refresh"])
        if not provider.health.get("token_file") and provider.id != "navidm:whatsapp":
            actions.append("logout")
    return actions


def provider_context(provider: Provider, profile_name: str | None = None, *, probe: bool = False) -> dict:
    selected = get_profile(provider.id, profile_name)
    state = "unknown"
    # OpenCLI and thenavidm status can run external commands. Only probe on request.
    if probe or provider.backend not in {"opencli", "navidm"}:
        try:
            state = auth_service.status(provider, selected, registry=registry()).state
        except (ClitwyError, OSError, ValueError, KeyringError):
            state = "unknown"
    return {
        "provider_id": provider.id,
        "profile": selected.name,
        "profiles": service.profile_list(provider.id),
        "env": service.env_show(provider.id, selected.name).env,
        "auth_status": state,
        "auth_actions": auth_actions(provider),
    }


def context(provider: str, profile: str, *, probe: bool) -> dict:
    if provider:
        info = provider_context(resolve(provider), profile or None, probe=probe)
    else:
        info = {
            "provider_id": "",
            "profile": "",
            "profiles": None,
            "env": service.env_show().env,
            "auth_status": "",
            "auth_actions": [],
        }
    return dict(**info, provider_ids=sorted(load_catalog()), refs=[ref.path for ref in service.secret_list().refs])


def change_profile(action: str, data: dict[str, str]) -> tuple[str, list[str]]:
    provider = resolve(data.get("provider", "")).id
    current = data.get("profile", "")
    name = data.get("name", "")
    args = ["profile", action, provider]
    if action == "add":
        service.profile_add(Profile(provider_id=provider, name=name))
    elif action == "copy":
        service.profile_copy(provider, current, name)
        args.append(current)
    elif action == "use":
        service.profile_use(provider, current)
        name = current
    elif action == "rm":
        updated = service.profile_remove(provider, current)
        return updated.default, [*args, current]
    else:
        raise ValueError("Invalid profile action")
    return name, [*args, name]


def change_secret(action: str, data: dict[str, str]) -> tuple[str | None, list[str]]:
    ref = SecretRef(path=data.get("ref", ""))
    if action == "reveal" and data.get("confirm") == "yes":
        return service.secret_get(ref, reveal=True).value, ["secret", "get", ref.path, "--reveal"]
    if action == "set" and "value" in data:
        service.secret_set(ref, data["value"])
    elif action == "rm":
        service.secret_remove(ref)
    else:
        raise ValueError("Invalid secret action or missing confirmation")
    return None, ["secret", action, ref.path]


def environment(action: str, data: dict[str, str], upload: bytes | None) -> tuple[list[str], bytes | None]:
    provider = resolve(data["provider"]).id if data.get("provider") else None
    profile = data.get("profile") or None
    scope = (provider, profile)
    key = data.get("key", "")
    prefix = ["--profile", profile] if profile else []
    suffix = ["--provider", provider] if provider else []
    args = [*prefix, "env", action]
    if action == "set" and "value" in data:
        service.env_set(key, data["value"], *scope)
        return [*args, key, *suffix], None
    if action == "unset":
        service.env_unset(key, *scope)
        return [*args, key, *suffix], None
    with TemporaryDirectory() as directory:
        path = Path(directory) / ".env"
        args.extend(suffix)
        if action == "import" and upload is not None:
            path.write_bytes(upload)
            service.env_import(path, *scope)
            return args, None
        if action == "export" and data.get("confirm") == "yes":
            service.env_export(path, *scope)
            return args, path.read_bytes()
    raise ValueError("Invalid environment action, upload or confirmation")


def auth_worker(args: list[str]) -> Callable:
    """Run the same service via the CLI with closed stdin and cancellable child process."""

    def worker(cancel: Event, log: Callable[[str], None]) -> None:
        if args[1] == "login":
            log("Complete sign-in in the browser window.")
        result = procs.run([sys.executable, "-m", "clitwy", *args], check=False, cancel=cancel, timeout=630)
        if result.exit_code:
            raise ValueError("Authentication failed")

    return worker
