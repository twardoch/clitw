# this_file: src/clitwy/backends/mcp2cli_adapter.py
"""Isolate upstream internals. Import mcp2cli only after the wrapper selects its directories."""

import contextlib
import os
from collections.abc import Iterator
from functools import wraps
from pathlib import Path
from typing import Any

from clitwy.quirks import REF_RESOLVERS, STREAM_LIMITS


def configure(cache: Path, config: Path) -> None:
    os.environ["MCP2CLI_CACHE_DIR"] = str(cache)
    os.environ["MCP2CLI_CONFIG_DIR"] = str(config)


def split_args(args: list[str]) -> tuple[list[str], list[str]]:
    import mcp2cli

    return mcp2cli._split_at_subcommand(args, mcp2cli._build_main_parser())


def invoke(args: list[str], name: str, include: list[str] | None = None) -> None:
    import mcp2cli

    profile = mcp2cli.BakeConfig(prog=name, include=include or [])
    mcp2cli._main_impl(args, bake_config=profile)


def exc_leaves(exc: BaseException) -> list[BaseException]:
    import mcp2cli

    return mcp2cli._exc_leaves(exc)


def pointer_lookup(spec: dict, fragment: str) -> Any:
    import mcp2cli

    return mcp2cli._json_pointer_lookup(spec, mcp2cli._json_pointer_tokens(fragment))


def native_main(name: str) -> int | None:
    import mcp2cli

    original = mcp2cli.resolve_refs
    try:
        if resolver := REF_RESOLVERS.get(name):
            mcp2cli.resolve_refs = resolver
        return mcp2cli.main()
    finally:
        mcp2cli.resolve_refs = original


def token_storage(url: str) -> Any:
    import mcp2cli

    return mcp2cli.FileTokenStorage(url)


def use_single_token_auth(provider) -> None:
    """Let the SDK select client auth, removing form credentials when it emits HTTP Basic."""
    context = provider.context
    native = context.prepare_token_auth

    def prepare(data, headers=None):
        form, outgoing = native(data, headers)
        if outgoing.get("Authorization", "").lower().startswith("basic "):
            form = {key: value for key, value in form.items() if key not in ("client_id", "client_secret")}
        return form, outgoing

    context.prepare_token_auth = prepare


@contextlib.contextmanager
def preserve_requested_scope(url: str) -> Iterator[None]:
    """Keep the selected permission scope when the SDK processes a broad provider challenge."""
    import mcp2cli

    original = mcp2cli.build_oauth_provider

    def build(server_url: str, **opts):
        auth = original(server_url, **opts)
        if server_url == url:
            use_single_token_auth(auth)
        scope = opts.get("scope")
        if server_url == url and scope and hasattr(auth, "_perform_authorization"):
            authorize = auth._perform_authorization

            async def scoped_authorize():
                # SDK 2.3 can replace the caller's scope with every scope the resource advertises.
                auth.context.client_metadata.scope = scope
                return await authorize()

            auth._perform_authorization = scoped_authorize
        return auth

    mcp2cli.build_oauth_provider = build
    try:
        yield
    finally:
        mcp2cli.build_oauth_provider = original


@contextlib.contextmanager
def schema_stream(name: str, url: str) -> Iterator[None]:
    """The transport is imported at call time without exposing its event-size option."""
    limit = STREAM_LIMITS.get(name)
    if not limit or url != limit[0]:
        yield
        return
    endpoint, event_bytes = limit
    from mcp.client import streamable_http

    original = streamable_http.streamable_http_client

    @wraps(original)
    def open_stream(url: str, **options):
        if url == endpoint:
            options.setdefault("max_sse_event_size", event_bytes)
        return original(url, **options)

    streamable_http.streamable_http_client = open_stream
    try:
        yield
    finally:
        streamable_http.streamable_http_client = original
