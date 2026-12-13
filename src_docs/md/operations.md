---
this_file: src_docs/md/operations.md
---

# MCP groups and diagnostics

## Inspect an MCP proxy group

The group commands operate on a local MCPProxy bridge configuration. Pass `--bridge-dir` once and `clitwy groups` remembers it for later runs, as long as the directory holds `mcp_config.json`. `CLITWY_MCPROXY_DIR` overrides the remembered directory without replacing it. With neither, the commands use `~/.mcpproxy` if it holds `mcp_config.json`. Otherwise they stop and ask for `--bridge-dir`. If a remembered directory loses its configuration, the commands warn and fall back. To forget it, delete `groups.json` from the clitwy data directory. `--config` and `--tags` name files directly; the other paths then come from `CLITWY_MCPROXY_DIR` or the directory of the given file. A bare `clitwy groups` lists each server’s current state, and `tag` without arguments shows the groups. Add `--md` to give each listed server or tag its own Markdown section.

```sh
clitwy groups --help
```

Use `scan` to add newly discovered servers to the local tag file. To enable a named group, pass its tag to `on`, for example `clitwy groups --bridge-dir ./bridge on @research` for a group named `research`.

## Diagnose one installed provider

Use `--kind` and `--only` to narrow the check, and `--timeout` to bound how long it can wait on a provider.

```sh
clitwy doctor --help
clitwy check --help
```

If shell lookup fails for a `mcx-*` launcher, run `clitwy run NAME --list --json` using the same `CLITWY_HOME` that you used to install it. If an installed command reports HTTP 401 or 403, check the provider's credential variable and account permissions. For a live read with a useful exit status, select the provider's `try` command from the [MCP](mcp.md) or [OpenAPI](openapi.md) guide.

Provider checks can make network requests. Inspect reachability, authentication and remaining quota separately. Unknown quota means the check could not establish a balance. Use `--allow-paid` only if you intend to pay for a probe, such as an Octen Pulse Search request.
