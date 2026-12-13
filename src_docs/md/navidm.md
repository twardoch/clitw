---
this_file: src_docs/md/navidm.md
---

# thenavidm connectors

Check which interfaces and authentication methods each connector offers. A CLI command and an MCP server can share a provider ID.

```sh
clitwy info navidm:whatsapp
clitwy info navidm:instagram
clitwy install --help
```

## Choose a runtime

- **37 root Node packages** use Node.js 22 or later, npm and npx. iMessage requires at least 22.13. Ordinary connectors use pinned npx packages by default, which may download on first run. Connectors requiring a source build install under `CLITWY_HOME/navidm` by default.
- **WhatsApp** has a nested npm package wrapping a Go executable. Install Go as well as Node. clitwy builds the pinned Go program and installs the wrapper in the private prefix by default.
- **Instagram** uses uv to install the Python distribution `thenavidm-instagram-mcp` from its pinned Git revision.

For a global Node installation, pass `--mode global` with the provider ID. This writes to npm's current global prefix. Select a writable prefix with `npm_config_prefix` before starting clitwy and keep it consistent. To change prefixes or modes, remove the managed connector in its original environment first.

## Select the account

Open the provider in **Catalog**, check its prerequisites and install it. Use [profiles](profiles.md) for separate accounts. Check the provider's required variables and complete any interactive sign-in before [exposing the MCP server](exposure.md). Keep a connector's account data out of agent configuration.
