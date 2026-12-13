# this_file: src/clitwy/quirks/higgsfield.py
"""Only this endpoint needs larger tools/list events."""

PROVIDERS = ("mcp:higgsfield", "mcx-higgsfield", "mcx-higgsfield-mcpo")
HIGGSFIELD_URL = "https://mcp.higgsfield.ai/mcp"
HIGGSFIELD_EVENT_BYTES = 8 * 1024 * 1024
