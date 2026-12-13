---
this_file: src_docs/md/adr/005-adapter.md
---

# ADR-5. Isolate mcp2cli internals

**Target for clitwy 3.** Keep the exact mcp2cli 3.9.0 pin. Move all private
API calls and monkeypatches into `clitwy/backends/mcp2cli_adapter.py`.
Contract tests check the signatures and behaviour the adapter relies on.
For an upgrade, update the pin and adapter together and rerun those tests.

Keep upstream mcp2cli intact. Pursue public hooks for OAuth provider
creation, reference resolution and directory configuration upstream.

Register provider-specific behaviour by provider ID under `clitwy/quirks/`.
Keep Higgsfield, DocuSign and LMNT handling in `higgsfield.py`, `docusign.py`
and `lmnt.py` respectively so the shared execution path needs no provider
name checks.
