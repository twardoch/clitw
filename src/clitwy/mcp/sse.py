# this_file: src/clitwy/mcp/sse.py
"""Compatibility entry point for callers selecting the schema stream by URL."""

from contextlib import AbstractContextManager

from clitwy.backends.mcp2cli_adapter import schema_stream
from clitwy.quirks.higgsfield import HIGGSFIELD_EVENT_BYTES, HIGGSFIELD_URL, PROVIDERS

__all__ = ["HIGGSFIELD_EVENT_BYTES", "HIGGSFIELD_URL", "higgsfield_schema_stream"]


def higgsfield_schema_stream(url: str) -> AbstractContextManager[None]:
    return schema_stream(PROVIDERS[0], url)
