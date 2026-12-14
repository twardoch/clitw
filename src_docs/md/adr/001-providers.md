---
this_file: src_docs/md/adr/001-providers.md
---

# ADR-1. One provider model, many backends

**Target for clitwy 3.** A `Provider` describes an installable item in the
[validated catalog](002-catalog.md). Its `backend` handles detection, install,
upgrade, removal, authentication, execution and agent exposure. This lets a
caller list every provider without installing its runtime.

| Backend       | Providers                                   | Execution                                                                                        |
| ------------- | ------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `mcp`         | Remote and stdio MCP servers                | In-process mcp2cli                                                                               |
| `openapi`     | OpenAPI and Swagger descriptions            | In-process mcp2cli                                                                               |
| `graphql`     | GraphQL endpoints                           | In-process mcp2cli with `--graphql`                                                              |
| `opencli`     | Sites, adapters and plugins                 | OpenCLI subprocess with `-f json`                                                                |
| `navidm`      | thenavidm connectors                        | Pinned npm package via npx or installed executable, using `--agent` where supported              |
| `clianything` | CLI-Anything harnesses and public registry  | Isolated uv tools for harnesses, approved managers for public packages, subprocess with `--json` |
| `local`       | Registered stdio MCP servers and plain CLIs | Local subprocess                                                                                 |

Only the [mcp2cli adapter](005-adapter.md) couples to upstream Python internals.
OpenCLI, Slipway and CLI-Anything stay outside the Python process. Select the
connector executable from its package metadata so Python and Go connectors
also work.
