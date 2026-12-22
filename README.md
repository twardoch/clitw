---
this_file: README.md
---

# clitwy

Find a provider, install it and give a coding agent access to the same tools you use in your terminal. The shell, Python API and optional browser interface share one catalog and installation directory.

This checkout contains clitwy 3.x. Use Python 3.12 or later. In the repository root, install the checkout with `uv tool install .` or include the browser interface with `uv tool install '.[gui]'`. Upgrading from 2.x? [Restore your existing launchers](src_docs/md/migration.md) before using them.

For an editable checkout, run `uv tool install --editable '.[gui]'` from the repository root. After a dependency change, run `uv tool install --reinstall --editable '.[gui]'` to refresh the isolated environment. Check `command -v clitwy` if an older launcher still runs.

## Shell

The wheel supplies `clitwy` and its alias `mcx`. Try the Countries GraphQL provider. You can register the endpoint and check local installation status offline.

```sh
clitwy info graphql:countries
clitwy install graphql:countries
clitwy status graphql:countries
```

For an example with a bundled schema, inspect the Wayback Machine's snapshot lookup. Listing operations here makes no request to the archive.

```sh
clitwy install openapi:archive-wayback
clitwy run openapi:archive-wayback --list --json
```

## Python

Use an interpreter with the package installed, such as the checkout's uv environment. A uv tool installation has its own interpreter.

```python
from clitwy.api import install, search

assert search("countries")
job = install("graphql:countries")
assert job.state == "succeeded", job.state
```

## Browser

```sh
clitwy gui --help
```

Start `clitwy gui` with the GUI extra installed. Open **Catalog**, search for **Countries** and select **Install**. If you ran either example above, the card already says **Installed**. Open the provider to manage it. Keep the local sign-in URL private. Stop the server with Ctrl+C.

## Choose a backend

| Source                                                                                          | What you can use                                                                                                                         |
| ----------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| [OpenAPI](src_docs/md/openapi.md), [MCP](src_docs/md/mcp.md), [GraphQL](src_docs/md/graphql.md) | Generate commands with mcp2cli from schemas or a server's tools.                                                                         |
| [OpenCLI](src_docs/md/opencli.md)                                                               | Browse 171 sites and manage plugins including Flow, GSC and [Vexy billing adapters](src_docs/md/opencli.md#vexy-billing-and-statements). |
| [thenavidm](src_docs/md/navidm.md)                                                              | Use 39 connectors including the Go-backed WhatsApp launcher and Python Instagram package.                                                |
| [CLI-Anything](src_docs/md/clianything.md)                                                      | Preview package installations and check which applications a harness needs.                                                              |
| [Local](src_docs/md/local.md)                                                                   | Register existing commands without copying their executables.                                                                            |

To check a private inventory without displaying its contents, run `clitwy info --file ~/env/envinfo.yaml --coverage`. The [metadata guide](src_docs/md/integrations.md) explains how records match bundled services.

To use OpenCLI through clitwy, replace `opencli` with `clitwy opencli run` in any command. It installs OpenCLI if needed and helps when several Chrome profiles are connected. See [the guide](src_docs/md/opencli.md#replace-opencli-with-clitwy). After installing a trusted OpenCLI plugin, run `clitwy opencli commands` to see which sites and commands the runtime discovered. Add a site name to limit the lookup to that site.

Browse the [getting started guide](src_docs/md/index.md), [profiles and credentials](src_docs/md/profiles.md), [agent setup and skills](src_docs/md/exposure.md) and [Python API](src_docs/md/automation.md). The [operations guide](src_docs/md/operations.md) covers groups and provider checks.

## Development

The [dependency notes](DEPENDENCIES.md) explain the runtime and optional extras. Edit documentation in `src_docs/md/` and agent instructions in `skills/`. Run `./test.sh` for offline tests, the wheel audit and these examples in temporary homes. Pass a quoted pytest marker expression as the sole argument to select an optional suite, for example `gui and not slow`. Network tests can contact real services. Builds derive versions from Git tags using hatch-vcs.
