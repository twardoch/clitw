# this_file: src/clitwy/backends/__init__.py
"""Resolve selectors and defer backend imports until a request needs the registry."""

from __future__ import annotations

from functools import cache
from importlib import import_module
from typing import TYPE_CHECKING

from clitwy.names import UnknownProvider, resolve_provider

if TYPE_CHECKING:
    from clitwy.core.models import Provider

    from .base import Backend, BackendRegistry


BACKENDS = {
    "mcp": "MCPBackend",
    "openapi": "OpenAPIBackend",
    "graphql": "GraphQLBackend",
    "local": "LocalBackend",
    "opencli": "OpenCLIBackend",
    "navidm": "NavidmBackend",
    "clianything": "CLIAnythingBackend",
}


@cache
def registry() -> BackendRegistry:
    # Defer Pydantic plugin discovery until the standalone MCP adapter has scoped warnings.
    from .base import BackendRegistry

    result = BackendRegistry()
    for module, cls in BACKENDS.items():
        result.register(getattr(import_module(f".{module}", __name__), cls)())
    return result


def get_backend(backend_id: str) -> Backend:
    return registry().get(backend_id)


def resolve(name: str) -> Provider:
    from clitwy.core.catalog import load_catalog

    providers = load_catalog()
    if name in providers:
        return providers[name]
    if ":" in name:
        raise UnknownProvider(f"Unknown provider {name}")
    names = {n: p for p in providers.values() for n in (p.name, *p.launchers)}
    if name in names:
        return names[name]
    aliases = {n: p.name for p in providers.values() for n in p.legacy_names}
    if name in aliases:
        return names[aliases[name]]
    return names[resolve_provider(name, names, aliases)]
