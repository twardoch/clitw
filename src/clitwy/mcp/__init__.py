# this_file: src/clitwy/mcp/__init__.py
"""Discover, install and exercise MCP server command-line clients."""

from .config import catalog

__all__ = ["catalog", "cli_install", "cli_try"]


def cli_install(argv: list[str], **kwargs) -> int:
    from clitwy.backends.mcp import MCPBackend

    return MCPBackend.cli_install(argv, **kwargs)


def cli_try(argv: list[str]) -> int:
    from clitwy.backends.mcp import MCPBackend

    return MCPBackend.cli_try(argv)
