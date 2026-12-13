# this_file: src/clitwy/secrets/oauth.py
"""Refresh a previously authorized native mcp2cli login without interactive OAuth or registration."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from filelock import FileLock

from clitwy.backends.mcp2cli_adapter import oauth_record, token_storage, use_single_token_auth
from clitwy.core.paths import home, profile_dir
from clitwy.mcp.config import digest

if TYPE_CHECKING:
    from clitwy.core.models import AuthState, Profile


def cache_dir(profile: Profile) -> Path:
    """The original profile retains the 2.x endpoint cache."""
    if profile.name == "default":
        return home() / "cache" / "mcp2cli"
    return profile_dir(profile.provider_id, profile.name) / "cache" / "mcp2cli"


def _directory(url: str, cache: Path) -> Path:
    return cache / "oauth" / digest(url)[:16]


def read_record(url: str, cache: Path, name: str) -> dict:
    try:
        data = json.loads(oauth_record(_directory(url, cache) / name).read_text())
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise TypeError("Invalid OAuth cache")
    return data


def _saved(url: str, cache: Path) -> tuple[dict, str | None]:
    token = read_record(url, cache, "tokens.json")
    access = token.get("access_token")
    if not isinstance(access, str) or not access or str(token.get("token_type", "bearer")).lower() != "bearer":
        return {}, None
    expiry = read_record(url, cache, "tokens_meta.json").get("expires_at")
    current = token.get("expires_in") is None if expiry is None else float(expiry) > time.time() + 10
    return token, access if current else None


def status(url: str, profile: Profile) -> AuthState:
    """Read local evidence without refreshing, prompting or disclosing the grant."""
    from clitwy.core.models import AuthState

    try:
        token, access = _saved(url, cache_dir(profile))
    except (OSError, ValueError, TypeError):
        return AuthState(state="unknown")
    if access:
        return AuthState(state="authenticated", message="Cached OAuth grant")
    return AuthState(state="expired" if token else "unauthenticated")


def logout(url: str, profile: Profile) -> None:
    cache = cache_dir(profile)
    with FileLock(str(_directory(url, cache) / ".refresh.lock"), timeout=20):
        storage = token_storage(url, cache)
        storage.clear_tokens()
        storage.clear_client_info()


def refresh_profile(url: str, profile: Profile) -> bool:
    cache = cache_dir(profile)
    with FileLock(str(_directory(url, cache) / ".refresh.lock"), timeout=20):
        return _renew(url, cache) == 200


def _renew(url: str, cache: Path) -> int | None:
    try:
        return asyncio.run(refresh(url, cache))
    except Exception:  # noqa: BLE001 -- OAuth exceptions may contain private request details.
        return None


async def refresh(url: str, cache: Path | None = None) -> int | None:
    import httpx2
    from mcp.client.auth import utils
    from mcp.client.auth.oauth2 import OAuthClientProvider
    from mcp.types import LATEST_PROTOCOL_VERSION

    storage = token_storage(url, cache)
    client = await storage.get_client_info()
    if not client or not getattr(client, "issuer", None):
        return None
    issuer = str(client.issuer)
    u = urlsplit(issuer)
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment:
        return None
    # Only the issuer on this endpoint's existing client registration can receive the refresh token.
    provider = OAuthClientProvider(server_url=url, client_metadata=client, storage=storage)
    use_single_token_auth(provider)
    await provider._initialize()
    if not provider.context.can_refresh_token():
        return None
    async with httpx2.AsyncClient(follow_redirects=False, timeout=8) as http:
        for path in utils.build_oauth_authorization_server_metadata_discovery_urls(issuer, url):
            response = await http.send(utils.create_oauth_metadata_request(path))
            if response.status_code != 200:
                continue
            _, metadata = await utils.handle_auth_metadata_response(response)
            if not metadata:
                continue
            utils.validate_metadata_issuer(metadata, issuer)
            target = urlsplit(str(metadata.token_endpoint))
            if (target.scheme, target.netloc) != (u.scheme, u.netloc) or target.query or target.fragment:
                return None
            provider.context.auth_server_url = issuer
            provider.context.oauth_metadata = metadata
            provider.context.protocol_version = LATEST_PROTOCOL_VERSION
            request = await provider._refresh_token()
            response = await http.send(request)
            if response.status_code == 200:
                return 200 if await provider._handle_refresh_response(response) else None
            return response.status_code
    return None


def cached_bearer(url: str, cache_dir: Path) -> str | None:
    try:
        token, access = _saved(url, cache_dir)
        if access or not token.get("refresh_token") or not read_record(url, cache_dir, "client.json"):
            return access
        with FileLock(str(_directory(url, cache_dir) / ".refresh.lock"), timeout=20):
            _, access = _saved(url, cache_dir)
            if access:
                return access
            status = _renew(url, cache_dir)
            if status == 200:
                return _saved(url, cache_dir)[1]
            print(
                "Cached OAuth refresh unavailable" + (f" (HTTP {status})" if status else "") + ".",
                file=sys.stderr,
            )
    except (FileNotFoundError, ValueError, TypeError):
        pass
    return None
