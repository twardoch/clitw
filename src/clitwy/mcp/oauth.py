# this_file: src/clitwy/mcp/oauth.py
"""Compatibility imports for the 2.x MCP wrappers."""

from clitwy.backends.mcp2cli_adapter import preserve_requested_scope, use_single_token_auth
from clitwy.secrets.oauth import cached_bearer, refresh

__all__ = ["cached_bearer", "preserve_requested_scope", "refresh", "use_single_token_auth"]
