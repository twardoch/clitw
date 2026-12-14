---
this_file: src_docs/md/adr/003-profiles.md
---

# ADR-3. Credentials and profiles

**Target for clitwy 3.** Give each provider a default profile and allow
user-named profiles such as `work` and `personal`. Bind environment names to
secret references or literals alongside OAuth token sets, browser profile
names and backend options. Store secrets in the OS keyring through `keyring`.
Retain the mode-0600 JSON fallback with ownership and symlink checks.

Resolve each value in priority order, taking the first defined value.

1. Process environment
1. Explicit `--env-file`
1. Selected provider profile
1. Global clitwy environment
1. Catalog default

Keep mcp2cli's `FileTokenStorage` layout and set `MCP2CLI_CACHE_DIR` per
profile. The adapter can later support keyring-backed token storage.

OpenCLI uses the selected Chrome profile and site login commands. Query
`opencli auth status -f json` without copying browser tokens. For thenavidm,
record tool-managed token locations for status and logout. Inject environment
credentials only when starting the tool. Keep plaintext secrets out of
[agent configuration](006-agents.md).
