# this_file: src/clitwy/backends/mcp2cli_adapter.py
"""Isolate upstream internals. Import mcp2cli only after the wrapper selects its directories."""

import contextlib
import os
from collections.abc import Iterator
from functools import wraps
from hashlib import sha256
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
    with _oauth_storage():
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
        with _oauth_storage():
            return mcp2cli.main()
    finally:
        mcp2cli.resolve_refs = original


@contextlib.contextmanager
def _keyring_errors() -> Iterator[None]:
    try:
        yield
    except Exception:  # noqa: BLE001 -- keyring plugins may include account details in their errors.
        raise ValueError("OAuth keyring unavailable") from None


class _KeyringEntry:
    """mcp2cli 3.9 also accesses client registration outside the TokenStorage methods."""

    def __init__(self, path: Path):
        import keyring

        with _keyring_errors():
            self.backend = keyring.get_keyring()
            priority = self.backend.priority
        if priority <= 0:
            raise ValueError("OAuth requires a working keyring when CLITWY_OAUTH_KEYRING=1")
        self.service = f"clitwy-oauth:{path.parent.resolve()}"
        self.name = path.name

    def exists(self) -> bool:
        with _keyring_errors():
            return self.backend.get_password(self.service, self.name) is not None

    def read_text(self) -> str:
        with _keyring_errors():
            value = self.backend.get_password(self.service, self.name)
        if value is None:
            raise FileNotFoundError(self.name)
        return value

    def write_text(self, value: str) -> None:
        with _keyring_errors():
            self.backend.set_password(self.service, self.name, value)

    def unlink(self) -> None:
        if self.exists():
            with _keyring_errors():
                self.backend.delete_password(self.service, self.name)


def oauth_record(path: Path) -> Path | _KeyringEntry:
    return _KeyringEntry(path) if os.getenv("CLITWY_OAUTH_KEYRING") == "1" else path


def _storage_type(directory: Path) -> type:
    import mcp2cli

    class ProfileStorage(mcp2cli.FileTokenStorage):
        _clitwy_storage = True

        def __init__(self, server_url: str):
            self._dir = directory / sha256(server_url.encode()).hexdigest()[:16]
            self._tokens_path = oauth_record(self._dir / "tokens.json")
            self._tokens_meta_path = oauth_record(self._dir / "tokens_meta.json")
            self._client_path = oauth_record(self._dir / "client.json")
            if isinstance(self._tokens_path, Path):
                self._dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    return ProfileStorage


def token_storage(url: str, cache_dir: Path | None = None) -> Any:
    import mcp2cli

    directory = cache_dir / "oauth" if cache_dir else mcp2cli.OAUTH_DIR
    return _storage_type(directory)(url)


@contextlib.contextmanager
def _oauth_storage(cache: Path | None = None) -> Iterator[None]:
    import mcp2cli

    if cache is None and (
        os.getenv("CLITWY_OAUTH_KEYRING") != "1" or getattr(mcp2cli.FileTokenStorage, "_clitwy_storage", False)
    ):
        yield
        return
    original = mcp2cli.FileTokenStorage
    mcp2cli.FileTokenStorage = _storage_type(cache / "oauth" if cache else mcp2cli.OAUTH_DIR)
    try:
        yield
    finally:
        mcp2cli.FileTokenStorage = original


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
def preserve_requested_scope(url: str, cache: Path | None = None) -> Iterator[None]:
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
        with _oauth_storage(cache):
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
