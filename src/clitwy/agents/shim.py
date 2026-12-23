# this_file: src/clitwy/agents/shim.py
"""Select a public native entry or resolve credentials at MCP launch."""

import asyncio
import logging
import os
from base64 import b64encode
from typing import Any
from urllib.parse import urlencode

from clitwy.core import procs
from clitwy.core.errors import AuthRequired, BridgeUnavailable, Unconfigured
from clitwy.core.models import MCPInstall, Profile, Provider
from clitwy.credentials import available_keys
from clitwy.mcp.config import HEADER_NAME, auth_variables, binding_auth, endpoint, presets
from clitwy.secrets.oauth import cache_dir, cached_bearer
from clitwy.secrets.profiles import get_profile, resolve_env


def _headers(spec: MCPInstall, values: dict[str, str]) -> dict[str, str]:
    if not spec.auth_env:
        return {key: values[name] for key, name in spec.auth_headers.items()}
    key = values[spec.auth_env]
    style = spec.auth_style or "bearer"
    if style == "basic":
        key = b64encode(key.encode()).decode("ascii")
    prefix = {
        "bearer": "Bearer",
        "basic": "Basic",
        "basic-token": "Basic",
        "authorization:Key": "Key",
        "authorization:token": "token",
    }.get(style)
    if prefix:
        return {"Authorization": f"{prefix} {key}"}
    if not HEADER_NAME.fullmatch(style):
        raise Unconfigured("Unsupported MCP header")
    return {style: key}


def native_entry(provider: Provider, agent: str, profile: str | None) -> dict | None:
    """Only public catalog URLs and environment references may enter client files."""
    spec = provider.install
    if not isinstance(spec, MCPInstall) or not spec.url or profile not in (None, "default"):
        return None
    if presets().get(provider.name, {}).get("url") != spec.url or spec.protocol in ("sse", "auto"):
        return None
    if agent not in {"claude-code", "cursor", "vscode", "opencode", "codex", "gemini"} or spec.auth_mode == "oauth":
        return None
    entry = {"httpUrl" if agent == "gemini" else "url": spec.url}
    if agent in {"claude-code", "vscode", "opencode"}:
        entry["type"] = "remote" if agent == "opencode" else "http"
    names = auth_variables(spec.model_dump())
    if not names:
        return entry if spec.auth_mode == "anonymous" else None
    style = spec.auth_style or "bearer"
    if agent == "gemini" or style == "basic" or style.startswith("query:") or not all(os.getenv(n) for n in names):
        return None
    if agent == "codex":
        if spec.auth_env and style == "bearer":
            return {**entry, "bearer_token_env_var": spec.auth_env}
        if ":" in style or style == "basic-token":
            return None
        return {**entry, "env_http_headers": _headers(spec, {n: n for n in names})}
    prefix = {"claude-code": "${", "opencode": "{env:"}.get(agent, "${env:")
    return {**entry, "headers": _headers(spec, {n: prefix + n + "}" for n in names})}


def _remote(provider: Provider, spec: MCPInstall, profile: Profile) -> tuple[str, str, dict[str, str]]:
    row = spec.model_dump(exclude_none=True)
    _, url, protocol = endpoint(row, {})
    mode = binding_auth(row, url)
    if mode == "anonymous":
        return url, protocol, {}
    if mode == "oauth":
        if not (token := cached_bearer(url, cache_dir(profile))):
            raise AuthRequired("Sign in to the MCP provider before launching the agent")
        return url, protocol, {"Authorization": f"Bearer {token}"}
    names = auth_variables(row)
    env, _ = resolve_env(provider, profile)
    if presets().get(provider.name, {}).get("url") == url:
        env = {**available_keys(), **env}
    if not names or not all(env.get(n) for n in names):
        raise Unconfigured("Missing MCP credentials")
    if any(ord(c) < 32 or ord(c) == 127 for n in names for c in env[n]):
        raise Unconfigured("Invalid MCP credentials")
    if spec.auth_env and spec.auth_style and spec.auth_style.startswith("query:"):
        query = urlencode({spec.auth_style.removeprefix("query:"): env[spec.auth_env]})
        return url + ("&" if "?" in url else "?") + query, protocol, {}
    return url, protocol, _headers(spec, env)


async def _bridge(url: str, protocol: str, headers: dict[str, str]) -> None:
    """Relay SDK messages in both directions, closing both transports on EOF."""
    import anyio
    import httpx2
    from mcp import stdio_server
    from mcp.client.sse import sse_client
    from mcp.client.streamable_http import streamable_http_client

    async def relay(source: Any, target: Any) -> None:
        async for message in source:
            if isinstance(message, Exception):
                raise message
            await target.send(message)
        group.cancel_scope.cancel()

    async with httpx2.AsyncClient(headers=headers, timeout=httpx2.Timeout(10, read=300)) as client:
        remote = (
            sse_client(url, headers=headers) if protocol == "sse" else streamable_http_client(url, http_client=client)
        )
        async with stdio_server() as local, remote as upstream, anyio.create_task_group() as group:
            group.start_soon(relay, local[0], upstream[1])
            group.start_soon(relay, upstream[0], local[1])


def serve(provider: str, profile: str | None = None) -> None:
    """Launch a pinned stdio command or relay a remote endpoint without printing secrets."""
    from clitwy.backends import get_backend, resolve

    record = resolve(provider)
    if "mcp" not in record.kind:
        raise Unconfigured("A plain CLI has no MCP transport")
    selected = get_profile(record.id, profile)
    spec = record.install
    if isinstance(spec, MCPInstall) and spec.url:
        connection = _remote(record, spec, selected)
        previous = logging.root.manager.disable
        try:
            # SDK transport diagnostics can include private query credentials.
            logging.disable(logging.CRITICAL)
            asyncio.run(_bridge(*connection))
        except Exception:  # noqa: BLE001 -- SDK errors may include a URL containing credentials.
            raise BridgeUnavailable("MCP connection failed") from None
        finally:
            logging.disable(previous)
        return
    command = get_backend(record.backend).serve_command(record, selected)
    env, _ = resolve_env(record, selected)
    procs.replace([command.command, *command.args], {**env, **command.env})
