# this_file: src/clitwy/backends/navidm/auth.py
"""Store profile secrets and leave tool-owned OAuth files with the connector."""

import json
import subprocess
from collections.abc import Callable
from getpass import getpass
from pathlib import Path

from clitwy.backends.common import job
from clitwy.core import procs
from clitwy.core.errors import Unconfigured
from clitwy.core.models import Job, Options, Profile, Provider, SecretRef
from clitwy.secrets.profiles import resolve_env, save_profile
from clitwy.secrets.store import KeyringStore


def _save(p: Provider, profile: Profile, values: dict) -> None:
    fields = {s.name: s for s in p.settings}
    if (
        not isinstance(values, dict)
        or not values
        or any(k not in fields or not isinstance(v, str) or not v.strip() for k, v in values.items())
    ):
        raise Unconfigured("Expected values for connector settings")
    for key, value in values.items():
        if key.endswith("_ACCOUNTS"):
            accounts = json.loads(value)
            if (
                not isinstance(accounts, list)
                or not accounts
                or not all(isinstance(item, dict) and item for item in accounts)
            ):
                raise Unconfigured("Expected a JSON array of accounts")
    store = KeyringStore()
    for key, value in values.items():
        if fields[key].secret:
            ref = SecretRef(path=f"clitwy/{p.id}/{profile.name}/{key}")
            store.set(ref, value)
            profile.env[key] = ref
        else:
            profile.env[key] = value
    save_profile(profile)


def login(p: Provider, profile: Profile, opts: Options, command: Callable[[Provider, str], list[str]]) -> Job:
    def authenticate() -> None:
        env, _ = resolve_env(p, profile)
        if "env" in opts:
            _save(p, profile, opts["env"])
            return
        if any(a.kind == "oauth" for a in p.auth) or p.id == "navidm:whatsapp":
            # The connector opens a browser or prints a QR code. Never persist its output in a job.
            subprocess.run(procs.startable([*command(p, "cli"), "login"], env), env=env, check=True, timeout=600)
            if p.id in {"navidm:google-photos", "navidm:tiktok"}:
                key = "GOOGLE_PHOTOS_REFRESH_TOKEN" if p.id.endswith("google-photos") else "TIKTOK_REFRESH_TOKEN"
                _save(p, profile, {key: getpass(f"Paste {key}: ")})
            if token := p.health.get("token_file"):
                path = Path(token).expanduser()
                for key in ("GSC_TOKEN_STORE", "THREADS_TOKEN_STORE", "YOUTUBE_MCP_HOME", "MASTODON_MCP_HOME"):
                    if env.get(key) and any(s.name == key for s in p.settings):
                        path = Path(env[key]).expanduser()
                        if key.endswith("_HOME"):
                            path /= Path(token).name
                profile.options["token_file"] = str(path)
                save_profile(profile)
            return
        fields = [s for s in p.settings if s.required or any(a.env == s.name for a in p.auth)]
        if p.id == "navidm:bluesky":
            fields = [s for s in p.settings if s.name in {"BLUESKY_IDENTIFIER", "BLUESKY_APP_PASSWORD"}]
        values = {s.name: (getpass if s.secret else input)(f"{s.name}: ") for s in fields}
        _save(p, profile, {k: v for k, v in values.items() if v})

    return job("login", p, authenticate)


def logout(p: Provider, profile: Profile) -> Job:
    def forget() -> None:
        if p.id != profile.provider_id:
            raise ValueError("Wrong profile")
        if profile.options.get("token_file") or p.id == "navidm:whatsapp":
            raise Unconfigured("Revoke the sign-in with the upstream connector")
        for field in p.settings:
            ref = profile.env.get(field.name)
            if not isinstance(ref, SecretRef):
                continue
            if ref.path == f"clitwy/{p.id}/{profile.name}/{field.name}":
                KeyringStore().delete(ref)
            del profile.env[field.name]
        save_profile(profile)

    return job("logout", p, forget)
