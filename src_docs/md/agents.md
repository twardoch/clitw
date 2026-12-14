---
this_file: src_docs/md/agents.md
---

# MCP settings and skills by client

Choose the client and scope before editing a file. A user setting follows you across projects. A project setting can run a command on a teammate's machine after they approve it. Review shared commands and skill scripts before trusting a project.

These are documented defaults checked on the dates below. [ADR-6](adr/006-agents.md) describes the clitwy integration. This reference does not establish that a client has run the launcher or expanded a header successfully.

## Where clients look

Paths starting with `~` are relative to the user's home. Other relative paths start at the project root. Append `<skill-name>/SKILL.md` to a skill directory.

| Client and sources                                                                                                                                                                                                                                                                                   | MCP file and format                                                                                                                                                                                                                                                   | Skills                                                                                                          | Checked    |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- | ---------- |
| Claude Code · [MCP](https://code.claude.com/docs/en/mcp) · [Skills](https://code.claude.com/docs/en/skills)                                                                                                                                                                                          | JSON `mcpServers` in `~/.claude.json` for user scope or `.mcp.json` for project scope. The default `claude mcp add` scope is local, private to one project under its path in `~/.claude.json`.                                                                        | User `~/.claude/skills`, project `.claude/skills`.                                                              | 2026-12-13 |
| Claude Desktop (chat) · [Local](https://modelcontextprotocol.io/docs/develop/connect-local-servers) · [Remote](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) · [Skills](https://support.claude.com/en/articles/12512180-use-skills-in-claude) | User JSON `mcpServers` in `~/Library/Application Support/Claude/claude_desktop_config.json` on macOS, `%APPDATA%\Claude\claude_desktop_config.json` on Windows or `~/.config/Claude/claude_desktop_config.json` on Linux. No shared project file documented for chat. | Upload a ZIP through Claude's skills UI. No watched local skills directory documented for chat.                 | 2026-12-13 |
| Codex CLI · [MCP](https://developers.openai.com/codex/mcp/) · [Skills](https://developers.openai.com/codex/skills/)                                                                                                                                                                                  | TOML `[mcp_servers.<name>]` in user `~/.codex/config.toml` or trusted project `.codex/config.toml`.                                                                                                                                                                   | User `~/.agents/skills`. Codex checks `.agents/skills` from the working directory up to the repository root.    | 2026-12-13 |
| Cursor editor · [MCP](https://cursor.com/docs/context/mcp) · [Skills](https://cursor.com/docs/context/skills)                                                                                                                                                                                        | JSON `mcpServers` in user `~/.cursor/mcp.json` or project `.cursor/mcp.json`. The linked docs now describe the Grok Build Agents Window.                                                                                                                              | User `~/.cursor/skills`, project `.cursor/skills`. Both scopes also support the shared convention below.        | 2026-12-13 |
| Gemini CLI · [Settings](https://geminicli.com/docs/reference/configuration/) · [MCP](https://geminicli.com/docs/tools/mcp-server/) · [Skills](https://geminicli.com/docs/cli/skills/)                                                                                                                | JSON `mcpServers` in user `~/.gemini/settings.json` or workspace `.gemini/settings.json`. The separate `mcp` object controls discovery.                                                                                                                               | User `~/.gemini/skills`, workspace `.gemini/skills`. Shared paths take precedence within each scope.            | 2026-12-13 |
| VS Code · [MCP](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) · [Skills](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference)                                                                                                                        | Copilot uses JSON `mcpServers` in `$COPILOT_HOME/mcp-config.json` (default `~/.copilot/mcp-config.json`) or workspace `.mcp.json`. The deprecated Local harness uses JSONC `servers` in the active user profile's `mcp.json` or workspace `.vscode/mcp.json`.         | Both use personal `~/.copilot/skills` and project `.github/skills`. Local also reads the shared paths.          | 2026-12-13 |
| Windsurf (legacy) · [Microsoft setup](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/coding-agent-mcp-skills) · [Vercel skills matrix](https://github.com/vercel-labs/skills/blob/main/docs/agents.md) · [Vendor redirect](https://docs.windsurf.com/windsurf/cascade/mcp)            | User JSON `mcpServers` in `~/.codeium/windsurf/mcp_config.json`. No verified project MCP path for legacy builds.                                                                                                                                                      | User `~/.codeium/windsurf/skills`, project `.windsurf/skills`.                                                  | 2026-12-13 |
| Devin Local · [MCP](https://docs.devin.ai/cli/extensibility/mcp/configuration) · [Skills and scopes](https://docs.windsurf.com/windsurf/cascade/skills)                                                                                                                                              | Current Windsurf links lead here. JSON `mcpServers` in user `~/.config/devin/mcp_config.json`, project `.devin/mcp_config.json` or private project override `.devin/mcp_config.local.json` from v3000.3.                                                              | User `~/.config/devin/skills`, project `.devin/skills`. Also reads shared paths and project `.windsurf/skills`. | 2026-12-13 |
| OpenCode · [Config](https://opencode.ai/docs/config/) · [MCP](https://opencode.ai/docs/mcp-servers/) · [Skills](https://opencode.ai/docs/skills/)                                                                                                                                                    | JSON or JSONC `mcp` in user `~/.config/opencode/opencode.json`, project `opencode.json` or `.opencode/opencode.json`. Each also accepts `.jsonc`.                                                                                                                     | User `~/.config/opencode/skills`, project `.opencode/skills`. Also reads shared paths and Claude Code skills.   | 2026-12-13 |
| Shared convention · [Codex](https://developers.openai.com/codex/skills/) · [Gemini](https://geminicli.com/docs/cli/skills/)                                                                                                                                                                          | Skills only. Each client still needs its own MCP configuration.                                                                                                                                                                                                       | User `~/.agents/skills`, project `.agents/skills`. Installing here can expose a skill to several clients.       | 2026-12-13 |

Verify the installed product before using a legacy path. The current Windsurf documentation redirects to Devin Local, so the legacy paths above rely on integration guides. Keep the two configurations separate.

## Keep credentials out of configuration

For stdio, the launcher resolves the profile at startup. This example shows the command shape for a client that accepts `mcpServers`. The provider and profile names are illustrative.

```json
{
  "mcpServers": {
    "clitwy-example": {
      "command": "clitwy",
      "args": ["serve", "example", "--profile", "work"]
    }
  }
}
```

Use an absolute executable path if the graphical client cannot find `clitwy`. Codex puts `command` and `args` in the server's TOML table. OpenCode uses `type: local` with the executable and arguments together in a `command` array. VS Code's editor-managed format uses `servers` and `type: stdio`.

## Remote MCP and environment variables

The client must see the environment variable when it connects. A variable passed to a stdio child may be unavailable to the client's HTTP transport. The table uses the client references above. It covers bundled Streamable HTTP endpoints with the default profile and exported credentials. It describes what clitwy writes. Individual clients still need testing in their launch environment.

| Client              | Anonymous endpoint    | API key header                                                                                        |
| ------------------- | --------------------- | ----------------------------------------------------------------------------------------------------- |
| Claude Code         | Native `type: http`   | Native `${TOKEN}`. Use a provider-specific variable because Claude protects some names.               |
| Claude Desktop chat | Bridge                | Bridge. Account connectors run remotely and cannot read local variables.                              |
| Codex CLI           | Native `url`          | Native `bearer_token_env_var` or `env_http_headers`. The bridge handles other authorization prefixes. |
| Cursor              | Native `url`          | Native `${env:TOKEN}`. The stdio `envFile` does not apply.                                            |
| Gemini CLI          | Native `httpUrl`      | Bridge until header expansion is verified.                                                            |
| VS Code Local       | Native `type: http`   | Native `${env:TOKEN}`. Copilot's separate configuration uses a different syntax.                      |
| Windsurf legacy     | Bridge                | Bridge until the installed build's header syntax is verified.                                         |
| OpenCode            | Native `type: remote` | Native `{env:TOKEN}`.                                                                                 |

The bridge also handles named profiles, private endpoints, SSE, OAuth, keys in query parameters and credentials requiring Base64 encoding. If a variable is missing at exposure time, clitwy writes a launcher entry so it can resolve credentials at startup. Sign in before launching an OAuth provider. Restart the launcher after changing credentials.

`clitwy serve` reserves standard output for protocol messages. For local servers it executes the backend command with its arguments and resolved environment. For remote servers it relays messages in both directions using the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk). The loopback test in `tests/test_agent_shim.py` checks tool discovery and invocation through the command without contacting an account.
