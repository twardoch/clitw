---
name: clitwy
description: Install, configure and run CLI tools and MCP servers with clitwy. Use when the user asks to find a provider by capability or tag, compare documented prices or personal costs, inspect arguments, call a tool, or verify the result.
metadata:
  this_file: skills/clitwy/SKILL.md
---

# Use a provider with clitwy

1. Browse all backends offline with `clitwy catalog --all --json` or narrow the search with `clitwy search WORD --json`. Keep the catalog ID (such as `openapi:archive-wayback`). Use `clitwy info ID --json` to find the launcher name (such as `mcx-archive-wayback-api`).
1. Review prerequisites and credentials before running `clitwy install ID`. Check `clitwy status ID`. For installed MCP and OpenAPI integrations, check `clitwy auth --list NAME` with the launcher name. If sign-in is needed, use `clitwy auth NAME` and let the user handle credentials.
1. For MCP and OpenAPI providers, inspect `clitwy run NAME --list --json`. Find the operation that implements the requested action, then read `clitwy run NAME OPERATION --help` to confirm argument names and required values.
1. Execute exactly the requested operation. Pass each argument as a separate string when using Python or a process API. For a paid, destructive or externally visible action, establish the user's intent and relevant limits first.
1. Check the exit status and the result payload. Report the requested fields, such as the capture timestamp or job ID. State whether you verified discovery, a live read, or a completed job. If a job submission times out, check the saved ID before submitting again.

## Choose an account

List profiles with `clitwy profile ls ID`. Create one with `clitwy profile add ID PROFILE` if requested. Use `clitwy run --profile PROFILE ID --help` for one invocation. Arguments after the ID go to the provider. Use `clitwy profile use ID PROFILE` only to change the default.

## Share a provider with an agent

Preview instructions with `clitwy skill show ID`. Review the diff with `clitwy agent expose ID --to claude-code --as skill --dry-run`, then remove `--dry-run` to apply it. To share this guide itself, use `clitwy agent expose clitwy --as skill` for the shared Codex skills directory. Check `clitwy skill ls` for stale skills and refresh one with `clitwy skill sync --name ID`.

## Open the local interface

With the `clitwy[gui]` extra installed, run `clitwy gui` to open the dashboard in a browser. Use `clitwy gui --no-browser` to print the local URL instead. Keep that URL private because it contains the session token.

## Find a historical copy of a page

```sh
clitwy install openapi:archive-wayback
clitwy run mcx-archive-wayback-api --list --json
clitwy run mcx-archive-wayback-api get-wayback-v1-available --help
clitwy run mcx-archive-wayback-api get-wayback-v1-available --url https://example.com/
```

Read `archived_snapshots.closest.url` and `timestamp` from the result. An empty `archived_snapshots` object means the lookup completed without finding a snapshot.

## Answer a price or metadata question

Read the canonical-name-to-record JSON. Check `price`, `currency`, `price_unit` and `sources.price`. For a bundled public rate, give the documented tier, source link and date when available. Label personal invoice or subscription amounts as the user's own costs. Compare amounts only when the currencies, units and scope match. When only a pricing URL is available, report that link and the unknown amount.

For an existing local metadata file the user wants you to consult, pass its path with `--file`. Use `clitwy info --data-path` to locate the default. Report only the fields needed to answer the question.

## Troubleshooting

- If the launcher is missing, confirm the install and run use the same `CLITWY_HOME`. `clitwy run` can locate a launcher without changing the shell's `PATH`.
- If MCP discovery succeeds but a call fails, preserve the tool name and exit status. Inspect the operation's help and the provider's authorization requirements.
- For a catalog-specific check, use `clitwy openapi try NAME` or `clitwy mcp try NAME`. Distinguish discovery-only results from live operation results. Keep tokens, authorization headers and private response bodies out of reports.
