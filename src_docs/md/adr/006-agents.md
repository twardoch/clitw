---
this_file: src_docs/md/adr/006-agents.md
---

# ADR-6. Ownership of agent settings and skills

**Target for clitwy 3.** Each `clitwy.agents.<client>` adapter manages its own
MCP entries and skills. Delegating writes to Slipway installers, cli-hub or
CLI-Anything plugins would create competing owners. Verify paths and formats
against current client documentation before implementing each adapter for
Claude Code, Claude Desktop, Codex CLI, Cursor, Gemini CLI, VS Code with
Copilot, Windsurf and OpenCode.

Choose `mcp`, `skill`, `both` or `none` for each provider and agent pair.
Use an upstream SKILL.md where available or generate one from discovered
tools, help and authentication notes for mcp2cli providers.

MCP entries use `clitwy serve <provider> [--profile P]` to resolve secrets at
spawn time. For remote HTTP providers, use native URLs when the client can
interpolate environment variables in headers. Otherwise use the launcher's
stdio bridge. Never save plaintext secrets in client configuration.

Show a unified diff on `--dry-run`. Back up changed files with timestamps,
mark managed entries with `clitwy` and preserve unrelated edits. Reapplying
the same settings makes no changes. Removal touches only entries clitwy created.
