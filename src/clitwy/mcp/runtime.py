# this_file: src/clitwy/mcp/runtime.py
"""Invoke an installed MCP wrapper without placing configured secrets in process arguments."""

from __future__ import annotations

import contextlib
import logging
import os
import re
import shlex
import sys
import warnings
from base64 import b64encode
from functools import cache
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, unquote, urlencode

from clitwy.backends import mcp2cli_adapter as adapter
from clitwy.credentials import available_keys, custom_mcp_value, oauth_client_variables
from clitwy.paths import home, registry_dir, uninstalled_names
from clitwy.secrets.oauth import cache_dir as oauth_cache_dir

from .config import (
    HEADER_NAME,
    PUBLIC_OAUTH_URLS,
    SAFE_PATH,
    auth_variables,
    connection_pin,
    endpoint,
    held,
    parts,
    presets,
    read_config,
    server_slug,
)
from .oauth import cached_bearer, preserve_requested_scope

if TYPE_CHECKING:
    from clitwy.core.models import Profile


def expand(value: str, conf: dict, seen: tuple = ()) -> str:
    """Resolve only named MCPProxy/environment references and reject cycles."""

    def replace(match):
        key = match.group(1)
        if key in seen or len(seen) >= 24:
            raise ValueError(f"cyclic environment reference for {key}")
        val = custom_mcp_value(key, conf)
        if not val:
            raise ValueError(f"missing configured environment variable {key}")
        return expand(val, conf, (*seen, key))

    result = re.sub(r"\$\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)\}", replace, value)
    if "${" in result or "\r" in result or "\n" in result:
        raise ValueError("unsupported secret reference or newline in connection settings")
    return result


def safe_transport(url: str, failures: list[int], challenge=None) -> None:
    """The MCP SDK uses httpx in v1 and httpx2 in v2. Pin redirects and SSE message destinations in either."""
    from importlib.util import find_spec

    import httpx

    clients = [httpx.AsyncClient]
    if find_spec("httpx2"):
        import httpx2

        if httpx2.AsyncClient not in clients:
            clients.append(httpx2.AsyncClient)
    expected = httpx.URL(url)
    for cls in clients:
        send = cls._send_single_request

        async def pinned(client, request, send=send):
            if (request.url.scheme, request.url.host, request.url.port) != (
                expected.scheme,
                expected.host,
                expected.port,
            ):
                raise ValueError("MCP server attempted a cross-origin connection")
            try:
                response = await send(client, request)
            except Exception as exc:
                if type(exc).__name__ == "ConnectError":
                    print("MCP endpoint connection failed (ConnectError).", file=sys.stderr)
                raise
            if (
                challenge
                and response.status_code == 401
                and re.search(
                    r"(?:^|,)\s*Bearer(?:\s|,|$)", response.headers.get("WWW-Authenticate", ""), re.IGNORECASE
                )
            ):
                challenge()
            if response.is_error:
                failures.append(response.status_code)
            return response

        cls._send_single_request = pinned


class Redact:
    """Retain diagnostics, removing private URLs and provider credentials before writing them."""

    def __init__(self, stream, values):
        self.stream = stream
        self.values = sorted(set(filter(None, values)), key=len, reverse=True)

    def write(self, text):
        for secret in self.values:
            text = text.replace(secret, "[redacted]")
        return self.stream.write(text)

    def __getattr__(self, name):
        return getattr(self.stream, name)


@cache
def _bundled_ids() -> dict[str, str]:
    from clitwy.core.catalog import load_catalog

    return {name: p.id for p in load_catalog(include_user=False).values() if p.backend == "mcp" for name in p.launchers}


def wrapper_profile(name: str) -> Profile | None:
    """Backend children receive an explicit selection. Direct launchers use the saved default."""
    if (provider_id := os.getenv("CLITWY_PROVIDER_ID")) and (profile := os.getenv("CLITWY_PROFILE")):
        from clitwy.core.models import Profile

        return Profile(provider_id=provider_id, name=profile)
    if not (home() / "profiles.json").exists():
        return None
    from clitwy.secrets.profiles import get_profile

    provider_id = _bundled_ids().get(name)
    return get_profile(provider_id) if provider_id else None


def pinned_args(args: list[str], auth_mode: str) -> tuple[set[str], bool]:
    # Subcommand arguments with these names still belong to the upstream tool.
    globals_, _ = adapter.split_args(args)
    flags = {arg.split("=", 1)[0] for arg in globals_}
    if flags & {
        "--mcp",
        "--spec",
        "--mcp-stdio",
        "--graphql",
        "--base-url",
        "--session",
        "--session-start",
        "--transport",
    }:
        raise ValueError("the installed wrapper pins its endpoint and transport")
    oauth = any(flag.startswith("--oauth") for flag in flags)
    if oauth and auth_mode != "oauth":
        raise ValueError("this MCP binding is not configured for OAuth")
    return flags, oauth


def invoke(state: str, source: str, name: str, pin: str, args: list[str], *, challenge=None) -> None:
    # mcp2cli binds its cache/config paths at import time; each installed wrapper is a separate process.
    if "CLITWY_HOME" in os.environ:
        os.environ["CLITWY_HOME"] = state
    os.environ["CLITW_HOME"] = state
    if name in uninstalled_names():
        raise ValueError("server was uninstalled")
    profile = wrapper_profile(name)
    cache_dir = oauth_cache_dir(profile) if profile else home() / "cache" / "mcp2cli"
    (cache_dir / "oauth").mkdir(mode=0o700, parents=True, exist_ok=True)
    adapter.configure(cache_dir, registry_dir())

    conf, rows = read_config(source, name)
    row = rows.get(name)
    if row is None or held(row):
        raise ValueError("server is removed, disabled or quarantined")
    mode, raw, transport = endpoint(row, conf, source=source)
    auth_mode = row["auth_mode"]
    if connection_pin(mode, raw, transport) != pin:
        raise ValueError("server endpoint changed; rerun clitwy mcp install")
    flags, oauth = pinned_args(args, auth_mode)
    if mode == "stdio":
        command = f'"{raw}"' if os.name == "nt" else shlex.quote(raw)
        adapter.invoke(["--mcp-stdio", command, *args], name)
        return
    url = expand(raw, conf)
    u = parts(url)
    anonymous_check = os.getenv("CLITW_MCP_ANONYMOUS_CHECK") == "1"
    if anonymous_check and (
        source != "catalog" or mode != "direct" or raw != url or args != ["--refresh", "--list", "--compact", "--json"]
    ):
        raise ValueError("anonymous check requires bundled discovery")
    if oauth and (
        "1" in (os.getenv("CLITWY_MCP_NONINTERACTIVE"), os.getenv("CLITW_MCP_NONINTERACTIVE")) or mode == "proxy"
    ):
        raise ValueError("interactive OAuth is disabled for this invocation")
    key_redactions = []
    if anonymous_check:
        headers = {}
    elif mode == "proxy":
        key = conf.get("api_key")
        headers = {"X-API-Key": expand(key, conf)} if key else {}
    else:
        headers = {key: expand(val, conf) for key, val in (row.get("headers") or {}).items()}
        if auth_mode == "oauth" and not oauth and not any(k.lower() == "authorization" for k in headers):
            if token := cached_bearer(url, cache_dir):
                headers["Authorization"] = "Bearer " + token
        elif auth_mode == "key" and not headers:
            catalog = presets()
            reviewed = catalog.get(name, {}) if source == "catalog" else {}
            if reviewed.get("url") != raw:
                reviewed = {}
            binding = (
                row
                if auth_variables(row)
                else reviewed or next((p for p in catalog.values() if p["url"] == raw and auth_variables(p)), {})
            )
            variables = auth_variables(binding)
            values = (
                available_keys()
                if variables and reviewed and variables == auth_variables(reviewed)
                else {
                    variable: expand(value, conf)
                    for variable in variables
                    if (value := custom_mcp_value(variable, conf))
                }
            )
            for variable in variables:
                if (value := values.get(variable)) and any(ord(c) < 32 or ord(c) == 127 for c in value):
                    raise ValueError("credential contains a control character")
            if header_vars := binding.get("auth_headers"):
                for header, variable in header_vars.items():
                    if not values.get(variable):
                        raise ValueError(
                            f"missing configured environment variable {variable}; run clitwy auth keys {name}"
                        )
                    headers[header] = values[variable]
            variable = binding.get("auth_env")
            if variable and (key := values.get(variable)):
                style = binding.get("auth_style", "bearer")
                if style.startswith("query:"):
                    url += ("&" if "?" in url else "?") + urlencode({style.removeprefix("query:"): key})
                    u = parts(url)
                elif style == "bearer":
                    headers["Authorization"] = "Bearer " + key
                elif style in ("authorization:Key", "authorization:token"):
                    headers["Authorization"] = style.removeprefix("authorization:") + " " + key
                    key_redactions.append(key)
                elif style in ("basic", "basic-token"):
                    token = b64encode(key.encode()).decode("ascii") if style == "basic" else key
                    headers["Authorization"] = "Basic " + token
                    key_redactions.append(key)
                else:
                    headers[style] = key
    if any(not HEADER_NAME.fullmatch(key) for key in headers):
        raise ValueError("invalid configured header name")
    public_urls = {p["url"] for p in presets().values()}
    private_url = raw not in PUBLIC_OAUTH_URLS and bool(
        u.query or (raw not in public_urls and not SAFE_PATH.fullmatch(u.path))
    )
    if oauth and (headers or private_url):
        raise ValueError("use explicit OAuth only on public endpoint URLs without configured credentials")
    # Permit the provider's standard OAuth metadata discovery and token endpoints only during explicit login.
    # All normal requests, including redirects and SSE posts, are origin-bound.
    failures = []
    if not oauth:
        safe_transport(url, failures, challenge)
    argv = ["--mcp", url, "--transport", transport]
    oauth_secrets = []
    if oauth:
        opts = row.get("oauth") or {}
        preset = presets().get(name, {})
        app_keys = oauth_client_variables(name, preset) if source == "catalog" and raw == preset.get("url") else {}
        for key, flag in (
            ("client_id", "--oauth-client-id"),
            ("client_secret", "--oauth-client-secret"),
            ("scopes", "--oauth-scope"),
            ("redirect_uri", "--oauth-redirect-uri"),
        ):
            if opts.get(key) and flag not in flags:
                v = opts[key]
                if key in app_keys:
                    variable = app_keys[key]
                    resolved = available_keys().get(variable)
                    if not resolved:
                        raise ValueError(
                            f"missing configured environment variable {variable}; run clitwy auth keys {name}"
                        )
                else:
                    resolved = " ".join(v) if isinstance(v, list) else expand(v, conf)
                argv.extend([flag, resolved])
                if key == "client_secret":
                    oauth_secrets.append(resolved)
    for idx, (key, val) in enumerate(headers.items()):
        variable = f"_CLITW_MCP_HEADER_{idx}"
        os.environ[variable] = val
        argv.extend(["--auth-header", f"{key}:env:{variable}"])
    redactions = [*headers.values(), *key_redactions, *oauth_secrets]
    redactions += [v.split(" ", 1)[1] for v in headers.values() if " " in v]
    if private_url:
        redactions.extend([url, *[v for values in parse_qs(u.query).values() for v in values]])
        redactions.extend(unquote(part) for part in u.path.split("/") if len(part) > 12)
    include = [server_slug(row) + "--*"] if mode == "proxy" else []
    with (
        contextlib.redirect_stderr(Redact(sys.stderr, redactions)),
        contextlib.redirect_stdout(Redact(sys.stdout, redactions)),
        preserve_requested_scope(url, cache_dir) if oauth else contextlib.nullcontext(),
        adapter.schema_stream(name, url),
    ):
        # Prevent an SDK logger retaining the original stderr from emitting an unredacted URL.
        if redactions:
            logging.disable(logging.CRITICAL)
        try:
            adapter.invoke(argv + args, name, include)
        except SystemExit as exc:
            if exc.code and failures:
                status = failures[-1]
                if status in (401, 403):
                    hint = " Check configured server credentials."
                    if auth_mode == "oauth" and not u.query and mode == "direct":
                        hint = f" To authorize, run clitwy auth oauth {name}."
                else:
                    hint = ""
                print(f"MCP endpoint returned HTTP {status}.{hint}", file=sys.stderr)
            raise
        except Exception as exc:  # noqa: BLE001 -- upstream MCP servers can raise arbitrary SDK errors.
            # Uncaught SDK groups can contain private URLs. Extract the HTTP status without displaying the URL.
            leaves = adapter.exc_leaves(exc)
            for leaf in leaves:
                code = getattr(getattr(leaf, "response", None), "status_code", None)
                if code is not None:
                    hint = " Check configured server credentials." if code in (401, 403) else ""
                    if code in (401, 403) and auth_mode == "oauth":
                        hint = f" To authorize, run clitwy auth oauth {name}."
                    raise ValueError(f"MCP request returned HTTP {code}.{hint}") from None
            reason = ", ".join(dict.fromkeys(type(leaf).__name__ for leaf in leaves))
            raise ValueError(f"MCP request failed ({reason}); check endpoint availability and credentials") from None


def main(argv: list[str]) -> int:
    if argv[:1] == ["--private"]:
        print(f"Run the installed {argv[1]} executable to use its private MCP binding.", file=sys.stderr)
        return 1
    if len(argv) < 4:
        print("Use clitwy mcp install to create an MCP wrapper.", file=sys.stderr)
        return 2
    try:
        with warnings.catch_warnings():
            # Pydantic has already discarded this incompatible optional plugin.
            warnings.filterwarnings(
                "ignore",
                message=(
                    r"^ImportError while loading the `logfire-plugin` Pydantic plugin, this plugin will not be installed\."
                    r"""\s+ImportError\("cannot import name '_ExtendedAttributes' from 'opentelemetry\.util\.types'"""
                ),
                category=UserWarning,
            )
            invoke(*argv[:4], argv[4:])
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"MCP wrapper: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
