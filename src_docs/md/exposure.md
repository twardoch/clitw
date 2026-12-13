---
this_file: src_docs/md/exposure.md
---

# Give an agent access

A skill tells the agent how to use a tool. An MCP entry lets the client connect to a server. Start by previewing a skill for Codex without modifying its settings.

```sh
clitwy agent ls
clitwy agent expose clitwy --as skill --to codex --dry-run
clitwy skill install clitwy --to codex --dry-run
clitwy agent status --to codex
```

Review the paths and diff before dropping `--dry-run`. The Codex shared skills directory can also be visible to other clients. See the [client reference](agents.md) for user and project locations.

## Publish an MCP server

1. Install an [MCP provider](mcp.md) and sign in using the intended profile.
2. On the provider page, select **Manage access**. Choose the client, profile, scope and access mode. The CLI accepts `--as mcp`, `--as skill`, `--as both` or `--as none` and a comma-separated client list after `--to`.
3. Preview the changes. Check whether the client will connect directly or launch the local bridge. Avoid raw credentials in configuration. Review project-level changes with anyone who will run them.
4. Apply the change and restart the client. Verify discovery and one intended read from the client itself.

## Maintain the files

```sh
clitwy agent doctor --to codex
clitwy agent sync --dry-run
clitwy skill sync --dry-run
clitwy agent unexpose --help
clitwy agent restore --help
```

Check for existing servers and local edits before synchronising. Unexpose removes unchanged managed entries. Restore replaces an agent's MCP configuration with a timestamped backup, so review subsequent edits first. The default restore selects the most recent backup.
