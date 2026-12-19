---
this_file: src_docs/md/mcp.md
---

# Model Context Protocol

Remote MCP providers discover tools by talking to the server. You can inspect the bundled description and register a public endpoint before contacting it.

```sh
clitwy info mcp:deepwiki-github-search
clitwy install mcp:deepwiki-github-search
clitwy mcp install --help
clitwy mcp try --help
```

To discover live tools, open the installed provider in **Catalog** and choose **Discover tools**, or pass `--list --json` after the provider ID in a run. A successful listing alone cannot establish that the account may call a particular tool.

## Bring your own server

The MCP installer accepts one of the following sources.

- `--endpoint` takes a name and a remote server URL.
- `--stdio` takes a name and an executable path. Quote paths containing spaces. The wrapper records the absolute path and starts the server when called.
- `--config` imports an MCP configuration file. Review its commands before trusting it.

```json
{
  "mcpServers": {
    "example": {"url": "https://example.org/mcp"}
  }
}
```

Replace the illustrative URL before importing. Set `--bin-dir` to choose where to export the launcher. See [agent setup](exposure.md) to make the server available to a client.

## Authentication

Names ending in `-mcp` use anonymous access, `-mcpk` needs a key and `-mcpo` uses OAuth. Configure the [selected profile](profiles.md) first. For example, Octen reads `OCTEN_API_KEY`. Its monitor-list check tests access to a monitor read. It cannot establish the remaining search balance.

## Fizen company accounts

Inspect and register the company MCP server.

```sh
mcx install mcp:fizen
mcx info mcp:fizen
```

Run `mcx mcp login mcx-fizen-mcpo` and approve access in your browser. Then run `mcx run mcp:fizen --list` to see the tools available to your account.

For key-based access, see the [read-only Company API](openapi.md#fizen-company-api) or [Open Banking for developers](openapi.md#fizen-open-banking).
