---
this_file: src_docs/md/index.md
---

# Get started with clitwy

Choose an integration in the catalog and install it once. Shell commands, [Python](automation.md) and the web interface use the same local registry when they run with the same home.

## Install from this checkout

Use Python 3.12 or newer and uv. In the repository root, use `uv tool install .` for the console or `uv tool install '.[gui]'` for both interfaces. The two commands installed by the wheel are `clitwy` and `mcx`. Follow the [migration guide](migration.md) if you have 2.x launchers.

## In the terminal

```sh
clitwy --help
clitwy search countries
clitwy info graphql:countries
clitwy install graphql:countries
clitwy status graphql:countries
```

The prefix in `graphql:countries` distinguishes this endpoint from similarly named site commands. Look for `installed` set to `true`. Discovering operations on [Countries](graphql.md) later requires internet access. To inspect an operation offline instead, try the [Wayback example](openapi.md).

## In the browser

```sh
clitwy gui --help
```

1. Start `clitwy gui`. It selects a free local port. Choose `--no-browser` to open the private URL yourself.
1. In **Catalog**, search for **Countries** and select the GraphQL backend. Open the matching card to check its requirements.
1. Select **Install** if needed. Follow the job log and check for **Installed** on the provider page. Return here to upgrade or uninstall.
1. Use [profiles](profiles.md) to separate accounts and [agents and skills](exposure.md) to preview what a client will receive.

Keep the login URL private and the server on loopback. Closing the tab leaves the server running. Stop it with Ctrl+C in the terminal.

## Where to go next

Browse [service metadata](integrations.md), connect an [MCP server](mcp.md), add a [local tool](local.md), or choose [OpenCLI](opencli.md), [thenavidm](navidm.md) or [CLI-Anything](clianything.md). Check [diagnostics](operations.md) when a launcher or login fails.
