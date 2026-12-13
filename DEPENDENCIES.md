---
this_file: DEPENDENCIES.md
---

# Dependencies

`mcp2cli` discovers commands and executes provider operations. clitwy targets version 3.9.0 because the integration uses its parser, registry and OAuth APIs. The MCP SDK and HTTPX handle protocol and transport respectively. PyYAML reads schemas, service metadata and group configuration. Platformdirs locates the user’s service metadata directory on each operating system. python-dotenv supports explicit credential configuration. FileLock serializes installers sharing the same state directory. On Windows, distlib creates native executables for exported provider commands.

Keyring stores profile secrets in the operating system credential store. If no backend is available, clitwy warns and uses a private file. Pydantic 2 validates provider catalogs, profiles, install specifications and job records shared by the CLI and web interface.

Typer and Rich render the command tree, completions and progress. tomlkit preserves comments when editing TOML agent configurations. jsonc-document edits JSONC without removing unrelated comments.

OpenAPI 3 inputs can be used directly. Swagger 2 inputs need the `swagger2openapi` converter or npm to fetch version 7.0.8. The development and documentation dependency groups in `pyproject.toml` provide pytest, Ruff, ProperDocs and MaterialX. Hatchling and hatch-vcs build the package, and the local tag helper calls gitnextver through uv.
