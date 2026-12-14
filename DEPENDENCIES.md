---
this_file: DEPENDENCIES.md
---

# Dependencies

## Core

| Package        | Role                                                                                                                                        |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| mcp2cli        | Discovers and invokes operations across MCP, OpenAPI and GraphQL. The adapter depends on the parser, registry and OAuth behaviour in 3.9.0. |
| mcp            | Implements MCP sessions and the stdio bridge for agent clients.                                                                             |
| httpx          | Makes HTTP requests for schema retrieval and health probes.                                                                                 |
| filelock       | Serialises installers updating the same registry.                                                                                           |
| distlib        | Creates native Windows launchers for exported commands.                                                                                     |
| python-dotenv  | Parses explicitly selected environment files, including quoted values.                                                                      |
| PyYAML         | Reads schemas, catalog overlays, service metadata and group configuration.                                                                  |
| platformdirs   | Locates user metadata in each operating system's data directory.                                                                            |
| pydantic       | Validates catalog, profile, install and job records at input boundaries.                                                                    |
| keyring        | Resolves secret references via the operating system's credential store. A missing backend triggers a warning and private file fallback.     |
| typer          | Builds the typed command tree, help and shell completions.                                                                                  |
| rich           | Displays progress and formatted CLI output.                                                                                                 |
| tomlkit        | Edits TOML agent settings while retaining comments and formatting.                                                                          |
| jsonc-document | Updates client JSONC files without stripping unrelated comments.                                                                            |
| psutil         | Finds child processes so cancelling a job also stops nested commands.                                                                       |

## Browser interface

The optional `gui` extra uses Starlette for ASGI routes and streaming responses, Uvicorn for the loopback server, Jinja2 for HTML templates and python-multipart for parsing forms. See [the stack comparison](src_docs/md/adr/012-amend-gui.md).

The wheel bundles htmx.org 2.0.11 (Zero-Clause BSD) for partial page updates and @alpinejs/csp 3.17.6 (MIT) for browser interactions under the content security policy. Both assets ship with their licences and load locally.

## Tools

OpenAPI 3 works directly. Swagger 2 conversion uses swagger2openapi or npm to fetch version 7.0.8. The provider guides describe additional runtime requirements for individual installations.

Hatchling and hatch-vcs build distributions with Git-derived versions. The local tag helper calls gitnextver through uv. Development uses pytest and Ruff. The `gui-test` group adds Playwright for browser tests and axe-core-python for accessibility checks. The `docs` group uses ProperDocs and MaterialX to build the site.
