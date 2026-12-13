---
name: clitwy
description: Install, configure and run CLI tools and MCP servers with clitwy. Use when the user asks to find a provider by capability or tag, compare documented prices or personal costs, inspect arguments, call a tool, or verify the result.
metadata:
  this_file: skills/clitwy/SKILL.md
---

# Use a provider with clitwy

1. Find a provider with `clitwy catalog --help` or `clitwy search WORD --json`. Read `clitwy info NAME --json` and preserve the canonical provider ID.
2. Run `clitwy install NAME` after reviewing the runtime and authentication requirements. Check `clitwy profile --help` to select an account and `clitwy auth --list NAME` before signing in. Use `clitwy --profile PROFILE run NAME --help` for a named profile.
3. For MCP and OpenAPI providers, inspect `clitwy run NAME --list --json`. Find the operation that implements the requested action, then read `clitwy run NAME OPERATION --help` to confirm argument names and required values.
4. Execute exactly the requested operation. Pass each argument as a separate string when using Python or a process API. For a paid, destructive or externally visible action, establish the user's intent and relevant limits first.
5. Check the exit status and the result payload. Report the requested fields, such as the capture timestamp or job ID. State whether you verified discovery, a live read, or a completed job. If a job submission times out, check the saved ID before submitting again.

## Share a provider with an agent

Preview instructions with `clitwy skill show NAME`. Use `clitwy agent expose NAME --to claude-code --as skill --dry-run` to review the change, then remove the dry-run flag to apply it. Use `clitwy skill ls` to find stale skills and `clitwy skill sync NAME` to update them. For a graphical interface, check `clitwy --help` for GUI availability in the installed version.

## Find a historical copy of a page

```sh
clitwy install mcx-archive-wayback-api
clitwy run archive-wayback-api --list --json
clitwy run archive-wayback-api get-wayback-v1-available --help
clitwy run archive-wayback-api get-wayback-v1-available --url https://example.com/
```

Read `archived_snapshots.closest.url` and `timestamp` from the result. An empty `archived_snapshots` object means the lookup completed without finding a snapshot.

## Answer a price or metadata question

Read the canonical-name-to-record JSON. Check `price`, `currency`, `price_unit` and `sources.price`. For a bundled public rate, give the documented tier, source link and date when available. Label personal invoice or subscription amounts as the user's own costs. Compare amounts only when the currencies, units and scope match. When only a pricing URL is available, report that link and the unknown amount.

For an existing local metadata file the user wants you to consult, pass its path with `--file`. Use `clitwy info --data-path` to locate the default. Report only the fields needed to answer the question.

## Troubleshooting

- If the launcher is missing, confirm the install and run use the same `CLITWY_HOME`. `clitwy run` can locate a launcher without changing the shell's `PATH`.
- If MCP discovery succeeds but a call fails, preserve the tool name and exit status. Inspect the operation's help and the provider's authorization requirements.
- For a catalog-specific check, use `clitwy openapi try NAME` or `clitwy mcp try NAME`. Distinguish discovery-only results from live operation results. Keep tokens, authorization headers and private response bodies out of reports.
