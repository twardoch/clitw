---
this_file: src_docs/md/local.md
---

# Local commands

Register an existing executable in the personal `catalog.yaml` alongside [your metadata](integrations.md#personal-notes-tags-and-costs). A local provider keeps the executable in place. Choose a unique ID and name.

```sh
clitwy info --data-path
```

The command prints the metadata **file**. Create `catalog.yaml` in the current data directory, separately from `envinfo.yaml`. Merge the following record into the `providers` list if the file already exists.

```yaml
providers:
  - id: local:git-version
    name: local-git-version
    backend: local
    kind: [cli]
    description: Show the installed Git version.
    source:
      origin: local
      version: "1"
      generated_at: "2026-12-13T00:00:00Z"
    install:
      backend: local
      command: git
      args: ["--version"]
```

Make sure Git is on PATH. Install `local:git-version` through **Catalog**, then run that ID with no extra arguments to print Git's version. The backend records the resolved program path and arguments. If either changes, review the new target before updating the registration. Removing the provider leaves Git installed.

For an executable that speaks MCP over standard input and output, use the [MCP installer](mcp.md) with `--stdio`. A plain CLI cannot serve an MCP session.
