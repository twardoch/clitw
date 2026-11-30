---
name: clitwy
description: Discover and invoke installed OpenAPI operations and MCP tools through clitwy. Use when the user asks to find a provider by capability or tag, compare documented prices or personal costs, inspect arguments, call a tool, or verify the result.
metadata:
  this_file: skills/clitwy/SKILL.md
---

# Use a clitwy provider

1. Match the user's task with `clitwy search WORD --json` or `clitwy search --tag TAG --json`. Inspect the selected name with `clitwy info NAME --json`. For a list limited to REST or MCP use `clitwy catalog openapi --json` or `clitwy catalog mcp --json`. Preserve the canonical name, including its authentication suffix.
2. Install the selected record with `clitwy openapi install NAME` or `clitwy mcp install NAME`. Use the catalog key, including `mcx-`. For a local MCP executable, use `clitwy mcp install --stdio NAME EXECUTABLE`. For a disposable session, set `CLITW_HOME` to a temporary directory, keep that setting across commands, and pass a temporary `--bin-dir` to the MCP installer.
3. Inspect `clitwy run NAME --list --json`. Find the operation that implements the requested action, then read `clitwy run NAME OPERATION --help` to confirm argument names and required values.
4. Execute exactly the requested operation. Pass each argument as a separate string when using Python or a process API. For a paid, destructive or externally visible action, establish the user's intent and relevant limits first.
5. Check the exit status and the result payload. Report the requested fields, such as the capture timestamp or job ID. State whether you verified discovery, a live read, or a completed job. If a job submission times out, check the saved ID before submitting again.

## Example: find a historical copy of a page

```sh
clitwy openapi install mcx-archive-wayback-api
clitwy run archive-wayback-api --list --json
clitwy run archive-wayback-api get-wayback-v1-available --help
clitwy run archive-wayback-api get-wayback-v1-available --url https://example.com/
```

Read `archived_snapshots.closest.url` and `timestamp` from the result. An empty `archived_snapshots` object means the lookup completed without finding a snapshot.

## Answer a price or metadata question

Read the canonical-name-to-record JSON. Check `price`, `currency`, `price_unit` and `sources.price`. For a bundled public rate, give the documented tier, source link and date when available. Label personal invoice or subscription amounts as the user's own costs. Compare amounts only when the currencies, units and scope match. When only a pricing URL is available, report that link and the unknown amount.

For an existing local metadata file the user wants you to consult, pass its path with `--file`. Use `clitwy info --data-path` to locate the default. Report only the fields needed to answer the question.

## Troubleshooting

- If the launcher is missing, confirm the install and run use the same `CLITW_HOME`. `clitwy run` can locate a launcher without changing the shell's `PATH`.
- If MCP discovery succeeds but a call fails, preserve the tool name and exit status. Inspect the operation's help and the provider's authorization requirements.
- For a catalog-specific check, use `clitwy openapi try NAME` or `clitwy mcp try NAME`. Distinguish discovery-only results from live operation results. Keep tokens, authorization headers and private response bodies out of reports.
