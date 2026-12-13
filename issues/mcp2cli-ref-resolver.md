---
this_file: issues/mcp2cli-ref-resolver.md
---

# Accept a custom OpenAPI reference resolver

Local issue draft for mcp2cli 3.9.0. Unsubmitted.

A schema with many references to the same nested definitions can expand into a much larger tree. Sharing identical resolved branches reduces memory use while retaining cycle cutoffs.

Please allow callers to supply a per-invocation callable taking the original spec and returning the resolved spec. Keep `resolve_refs` as the default. Public JSON pointer lookup would let a resolver reuse the native handling of escaped names and array indices.

Test two references to one schema, a cycle, an escaped key and an array index. Verify that only the configured invocation uses the custom resolver and that an exception leaves the next invocation unchanged.

See [the pointer helpers and resolver replacement](../src/clitwy/backends/mcp2cli_adapter.py#L38-L53).
