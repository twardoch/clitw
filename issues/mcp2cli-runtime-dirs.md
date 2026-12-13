---
this_file: issues/mcp2cli-runtime-dirs.md
---

# Select cache and configuration directories at invocation time

Local issue draft for mcp2cli 3.9.0. Unsubmitted.

Importing the library before selecting a profile binds cache and configuration paths too early. Changing the environment later cannot reliably isolate OAuth tokens and baked registrations between profiles.

Please accept explicit cache and configuration paths on the Python invocation path and derive token storage paths from the selected cache. Preserve environment variables and existing platform defaults for callers omitting the paths.

Import once, then run two invocations with separate temporary directories and the same endpoint. Verify the second sees neither the first registration nor its tokens. Confirm an unconfigured third invocation still uses the original defaults.

See [the directory setup before import](../src/clitwy/backends/mcp2cli_adapter.py#L14-L22) and [token storage construction](../src/clitwy/backends/mcp2cli_adapter.py#L56-L59).
