# this_file: tests/test_mcp2cli_adapter.py
"""Pin the embedding surface and exercise the real parser, dispatcher and scoped hooks."""

import asyncio
import sys
from importlib.metadata import version
from inspect import signature

import mcp2cli
import pytest
from mcp.client import streamable_http

from clitwy.backends import mcp2cli_adapter as adapter
from clitwy.quirks import REF_RESOLVERS, RETIREMENTS, STREAM_LIMITS

SIGNATURES = {
    "_main_impl": "(argv: 'list[str]', bake_config: 'BakeConfig | None' = None)",
    "_split_at_subcommand": "(argv: 'list[str]', pre_parser: 'argparse.ArgumentParser') -> 'tuple[list[str], list[str]]'",
    "_build_main_parser": "() -> 'argparse.ArgumentParser'",
    "_exc_leaves": "(exc: 'BaseException') -> 'list[BaseException]'",
    "_json_pointer_lookup": "(root, tokens: 'list[str]')",
    "_json_pointer_tokens": "(fragment: 'str') -> 'list[str]'",
    "build_oauth_provider": "(server_url: 'str', *, client_id: 'str | None' = None, client_secret: 'str | None' = None, client_name: 'str' = 'mcp2cli', scope: 'str | None' = None, redirect_uri: 'str | None' = None, flow: 'str' = 'auto', manual_callback: 'bool' = False) -> \"'httpx.Auth'\"",
    "resolve_refs": "(spec: 'dict') -> 'dict'",
    "main": "()",
    "FileTokenStorage": "(server_url: 'str')",
    "BakeConfig": "(include: 'list[str]' = <factory>, exclude: 'list[str]' = <factory>, methods: 'list[str]' = <factory>, prog: 'str | None' = None, description: 'str | None' = None) -> None",
}
STREAM_SIGNATURE = "(url: 'str', *, http_client: 'httpx2.AsyncClient | None' = None, terminate_on_close: 'bool' = True, max_sse_event_size: 'int | None' = 1048576) -> 'AsyncGenerator[TransportStreams, None]'"


@pytest.mark.parametrize("name", SIGNATURES)
def test_signature(name):
    assert version("mcp2cli") == "3.9.0"
    assert str(signature(getattr(mcp2cli, name))) == SIGNATURES[name]


def test_parser_and_dispatcher(capsys):
    assert adapter.split_args(["--base-url", "https://example.org", "get", "--spec"]) == (
        ["--base-url", "https://example.org"],
        ["get", "--spec"],
    )
    with pytest.raises(SystemExit) as exc:
        adapter.invoke(["--version"], "fixture")
    assert exc.value.code == 0
    assert "3.9.0" in capsys.readouterr().out
    leaves = [TypeError(), ValueError()]
    assert adapter.exc_leaves(ExceptionGroup("root", [leaves[0], ExceptionGroup("inner", leaves[1:])])) == leaves


def test_native_dispatch_restores_resolver(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["fixture", "--version"])
    original = mcp2cli.resolve_refs
    with pytest.raises(SystemExit) as exc:
        adapter.native_main("mcx-docusign-api")
    assert exc.value.code == 0 and "3.9.0" in capsys.readouterr().out
    assert mcp2cli.resolve_refs is original
    spec = {"a/b": [{"~": {"type": "string"}}], "ref": {"$ref": "#/a~1b/0/~0"}}
    resolver = REF_RESOLVERS["mcx-docusign-api"]
    assert REF_RESOLVERS["openapi:docusign"] is REF_RESOLVERS["mcx-docusign"] is resolver
    assert resolver(spec) == original(spec)
    assert resolver(spec)["ref"] == {"type": "string"}


def test_storage_and_oauth_scope(monkeypatch, tmp_path):
    monkeypatch.setattr(mcp2cli, "OAUTH_DIR", tmp_path)
    url = "https://example.org/mcp"
    assert asyncio.run(adapter.token_storage(url).get_client_info()) is None
    original = mcp2cli.build_oauth_provider
    with adapter.preserve_requested_scope(url):
        auth = mcp2cli.build_oauth_provider(url, scope="read", manual_callback=True, flow="authorization_code")
        assert auth.context.client_metadata.scope == "read"
    assert mcp2cli.build_oauth_provider is original


def test_stream_patch_is_scoped():
    original = streamable_http.streamable_http_client
    assert str(signature(original)) == STREAM_SIGNATURE
    url = "https://mcp.higgsfield.ai/mcp"
    assert STREAM_LIMITS["mcp:higgsfield"] == STREAM_LIMITS["mcx-higgsfield"] == STREAM_LIMITS["mcx-higgsfield-mcpo"]
    for name, endpoint in [("other", url), ("mcx-higgsfield", url + "/other")]:
        with adapter.schema_stream(name, endpoint):
            assert streamable_http.streamable_http_client is original
    with adapter.schema_stream("mcx-higgsfield-mcpo", url):
        assert streamable_http.streamable_http_client is not original
    assert streamable_http.streamable_http_client is original


def test_retirement_migration_only_receives_launcher_names():
    assert set(RETIREMENTS) == {"mcx-lmnt", "mcx-lmnt-apik"}
