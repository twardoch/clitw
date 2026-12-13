---
this_file: src_docs/md/integrations.md
---

# Connect an OpenAPI service or an MCP server

Choose the integration by interface. An OpenAPI command gets its arguments from an API description. An MCP command discovers tools that the running MCP server exposes. A provider can publish both, with different operations and authentication requirements.

| Task | OpenAPI | MCP |
| --- | --- | --- |
| Find catalog names | `clitwy catalog openapi --json` | `clitwy catalog mcp --json` |
| See installation options | `clitwy openapi install --help` | `clitwy mcp install --help` |
| See probe options | `clitwy openapi try --help` | `clitwy mcp try --help` |

## Service metadata

Start with a word, then inspect a matching launcher. `clitwy info` without a name lists brief summaries. With names it gives detailed records, including documentation, tags and available prices.

```sh
clitwy search archive
clitwy info mcx-archive-wayback-api mcx-openai-apik
clitwy info mcx-openai-apik --json
```

Search words are case-insensitive substrings. More than one word narrows the results to records matching every word. Use `--tag` for an exact tag or `--substring` for a phrase. Both can be combined with a sort.

```sh
clitwy search --substring wayback --sort key
clitwy search --tag research --sort price --json
```

`--sort price` orders raw numbers from lowest to highest and places unknown amounts last. It does no currency or unit conversion. Compare prices for the same workload and billing unit. In JSON, `sources.price` identifies the source of the amount. A service can have a pricing link even when its numeric rate is unknown.

For example, run `clitwy info mcx-tavily-apik`. The public rate checked on 2026-11-24 was **USD 0.008 per API credit** on Tavily’s pay-as-you-go plan. A basic search uses one credit and an advanced search uses two. [Tavily credits and pricing](https://docs.tavily.com/documentation/api-credits)

### Personal notes, tags and costs

Print the path clitwy will read on this machine. You can also point either command at another YAML file with `--file`.

```sh
clitwy info --data-path
clitwy info mcx-openai-apik --file ./envinfo.yaml
```

The default file lives in the platform's user data directory. Create its parent directories if needed. The table shows typical locations.

| Platform | Default file |
| --- | --- |
| macOS | `~/Library/Application Support/com.twardoch.clitw/data/envinfo.yaml` |
| Linux | `$XDG_DATA_HOME/com.twardoch.clitw/data/envinfo.yaml`, normally `~/.local/share/com.twardoch.clitw/data/envinfo.yaml` |
| Windows | `%LOCALAPPDATA%\com.twardoch.clitw\data\envinfo.yaml` |

Copy this example into `envinfo.yaml` to record an illustrative **personal monthly cost**. Replace the amount with your own figure. The top-level name selects the OpenAI REST binding.

```yaml
mcx-openai-apik:
  note: Monthly spend recorded from my invoice.
  tags: [research, monthly-review]
  price: 12
  currency: USD
  price_unit: month
```

```sh
clitwy search --file ./envinfo.yaml --tag monthly-review --sort price
clitwy info mcx-openai-apik --file ./envinfo.yaml --json
```

A supplied tag list replaces that record's tags. Setting any of `price`, `currency`, `price_unit` or `price_model` starts a new price record and clears the inherited pricing details. Supply the amount, currency and unit together when you know them. Zero is a valid amount. To retain the public price, add just a note or tags.

### Reuse an older envinfo inventory

Try the existing file directly with `--file`. Older inventories can key a record by a credential **variable name**. An explicit `cli` identifies a launcher. An unambiguous match to a reviewed variable name also connects the metadata to its service. A canonical launcher record takes precedence for fields that it supplies.

```yaml
OPENAI_API_KEY:
  cli: mcx-openai-apik
  note: Use this integration for the text research project.
```

```sh
clitwy info mcx-openai-apik --file ./envinfo.yaml --json
```

Keep API keys in your credential store. The metadata reader ignores the legacy `key` field. If one variable is shared by several services, key your note or cost by the exact launcher name to select the intended integration.

## Build a standalone command

```sh
mcxadmin-build-mcp mcx-deepwiki-github-search-mcp
mcx-deepwiki-github-search-mcp --list --compact
mcxadmin-build-openapi mcx-archive-wayback-api
mcx-archive-wayback-api --list --json
```

Provider names end in `-api` or `-mcp`. The final `k` selects key authentication and `o` selects OAuth. A bare suffix identifies a binding without service credentials. Pass `--bin-dir DIR` to place exported commands in a directory on your shell's PATH. Existing commands from other installations are preserved. Both installers store their managed wrappers under `CLITW_HOME/bin`. The MCP installer also exports a command by default, while the OpenAPI builder exports standalone OpenAPI commands.

## Authorize installed providers

Run `clitwy auth --list` for a status check. Run `mcxadmin-auth` or `clitwy auth` in a terminal to sign in one provider at a time and configure API keys. Each browser login requires your confirmation. A successful tool listing can still leave account operations protected. Pika's authorization check also reads its app list.

Pass a provider name to authorize just that provider. To resume a bulk run, pass `all --skip-through NAME`. This skips every attempt through that provider, including the named provider. Bulk auth checks MCP bindings in launcher-name order first, then offers API keys in credential-variable order. For a key-only provider, resume starts after its last credential variable. An uninstalled OAuth provider can still serve as a resume marker.

```sh
clitwy auth mcx-pika-mcpo
clitwy auth all --skip-through mcx-pika-mcpo
mcxadmin-oauth --list
mcxadmin-oauth mcx-pika-mcpo mcx-runway-mcpo
clitwy auth keys --list
clitwy auth keys mcx-openai-apik
clitwy mcp try mcx-pika-mcpo mcx-runway-mcpo
```

`mcxadmin-oauth`, `clitwy auth oauth` and `clitwy mcp login` select the same guided OAuth flow. Use the same `CLITW_HOME` when building, authorizing and running a tool. A provider reporting HTTP 429 needs a later retry. A provider requiring an API key or an administrator's approval may need an action in that provider's account.

Set `CLITW_DOTENV` to the path of an existing dotenv file to reuse matching credentials. Exported environment variables take precedence. Keys entered through the wizard are stored in `CLITW_HOME/credentials.json`, with mode 0600 on POSIX. A configured key still needs verification against its provider. An OpenAPI launcher ending in `-apio` takes an OAuth token obtained from that provider. Use `clitwy auth keys NAME` to see the expected variable.

Gmail and Google Drive need a registered Google OAuth desktop app. Run `clitwy auth keys gmail google-drive` to enter the client ID and secret, then `mcxadmin-oauth gmail google-drive` to grant access. Each provider asks for consent separately.

To rename commands from an older installation using its existing schemas, run both offline migrations.

```sh
clitwy openapi install --migrate-names
clitwy mcp install --migrate-names
```

## Uninstall a provider

```sh
clitwy uninstall mcx-deepwiki-github-search-mcp
```

Uninstall removes the local registration, generated launcher and recorded PATH exports. It records the provider name under `CLITW_HOME` so later bulk setup, custom configuration imports and authorization skip it. Source configurations and stored credentials stay in their original locations.

## Discover an OpenAPI operation

Install once, then inspect the operation list and its parameters. The Wayback schema ships with clitwy. Other entries can fetch a public schema during installation.

```sh
clitwy openapi install mcx-archive-wayback-api
clitwy run archive-wayback-api --list --json
clitwy run archive-wayback-api get-wayback-v1-available --help
clitwy openapi try mcx-archive-wayback-api
```

A bulk `clitwy openapi install` reports a skip if a bundled schema cannot be downloaded or exposes no usable operations. It also skips services that need your own API base. For those, use `clitwy openapi install NAME --base-url URL` with your deployment URL and invoke the result with `clitwy run NAME`. A failed refresh keeps any previously working binding.

The last command in the example runs the catalog's reviewed check. Read the individual result to tell whether the check exercised the live API, inspected a local schema, or needed credentials. The provider's actual response to your own operation is available through `clitwy run`.

## Install your own OpenAPI description

Suppose you maintain a service with a status route. Save the following document as `status.json`.

```json
{
  "openapi": "3.0.3",
  "info": {"title": "Status service", "version": "1.0"},
  "paths": {
    "/status": {
      "get": {
        "operationId": "status",
        "responses": {"200": {"description": "Current service status"}}
      }
    }
  }
}
```

Install the local description and inspect it. These commands only need the file. To call `status` itself, you must also have the corresponding server running at the specified base URL.

```sh
clitwy openapi install --name local-status --spec ./status.json --base-url http://127.0.0.1:8042
clitwy run local-status --list --json
clitwy run local-status status --help
```

For a protected service, supply an environment reference at installation, for example `--auth-header 'Authorization:Bearer env:STATUS_API_TOKEN'`. Use `clitwy run` for a custom integration. The `mcx-*` package entry points cover providers with a configured default endpoint.

## Discover a remote MCP tool

DeepWiki is a remote server that answers questions about public GitHub repositories. Discovery contacts the server, so network availability can affect even a tool listing.

```sh
clitwy mcp install mcx-deepwiki-github-search-mcp
clitwy run deepwiki-github-search-mcp --list --json
clitwy run deepwiki-github-search-mcp read-wiki-structure --help
clitwy mcp try mcx-deepwiki-github-search-mcp --timeout 30 --jobs 1
```

Octen's hosted server uses `OCTEN_API_KEY`. Supply the key through your environment or select its dotenv file using `CLITW_DOTENV`.

```sh
clitwy mcp install octen
mcx-octen-mcpk --list --compact
clitwy mcp try octen
```

The Octen probe reads up to one monitor to verify that the server accepts your key. Search access and remaining credits depend on your Octen plan. [Octen MCP documentation](https://docs.octen.ai/integrations/octen-mcp-server)

## Use your own MCP configuration

Supply an HTTPS endpoint and choose a local name, or import your own configuration file. Replace the example URL before installing it.

```sh
clitwy mcp install --endpoint example https://example.org/mcp
clitwy mcp install --config ./mcp.json
```

Use `--stdio` to install a local executable that communicates over standard input and output. The wrapper records its absolute path and starts it when you run a command.

```sh
clitwy mcp install --stdio local-server "/path/to/MCP Server"
clitwy run local-server --list --compact
clitwy mcp try local-server
```

`clitwy mcp install` exports the `mcx-*` command to `$XDG_BIN_HOME` or `~/.local/bin` on macOS and Linux, and to the Python user scripts directory on Windows. Set `--bin-dir DIR` to export into a different directory.

A minimal `mcp.json` uses an `mcpServers` object whose keys name the services.

```json
{
  "mcpServers": {
    "example": {"url": "https://example.org/mcp"}
  }
}
```

Export credentials in the process that invokes the provider. For an MCP setup that reads a dotenv file, opt in explicitly with `CLITW_DOTENV`. Keep that file outside source control. For an OAuth-enabled MCP integration, run `mcxadmin-oauth NAME` to start the provider’s sign-in and verify access. Keep the same `CLITW_HOME` for subsequent commands so they can find the saved state.

Use `clitwy catalog` when you need the package's bundled inventory. Use `clitwy run NAME --list --json` when you need the commands available on a particular installed integration.
