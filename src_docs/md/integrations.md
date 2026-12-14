---
this_file: src_docs/md/integrations.md
---

# Find a service

Use the provider ID to distinguish [OpenAPI](openapi.md), [MCP](mcp.md) and [GraphQL](graphql.md) integrations with similar names. A provider can publish several interfaces with different authentication requirements.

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

### Personal notes, tags and costs

Print the path clitwy will read on this machine. You can also point either command at another YAML file with `--file`.

```sh
clitwy info --data-path
```

The default file lives in the platform's user data directory. Create its parent directories if needed. The table shows typical locations.

| Platform | Default file                                                                                                            |
| -------- | ----------------------------------------------------------------------------------------------------------------------- |
| macOS    | `~/Library/Application Support/com.twardoch.clitwy/data/envinfo.yaml`                                                   |
| Linux    | `$XDG_DATA_HOME/com.twardoch.clitwy/data/envinfo.yaml`, normally `~/.local/share/com.twardoch.clitwy/data/envinfo.yaml` |
| Windows  | `%LOCALAPPDATA%\com.twardoch.clitwy\data\envinfo.yaml`                                                                  |

Copy this example into `envinfo.yaml` to record an illustrative **personal monthly cost**. Replace the amount with your own figure. The top-level name selects the OpenAI REST binding.

```yaml
mcx-openai-apik:
  note: Monthly spend recorded from my invoice.
  tags: [research, monthly-review]
  price: 12
  currency: USD
  price_unit: month
```

A supplied tag list replaces that record's tags. Setting any of `price`, `currency`, `price_unit` or `price_model` starts a new price record and clears the inherited pricing details. Supply the amount, currency and unit together when you know them. Zero is a valid amount. To retain the public price, add just a note or tags.

### Reuse an older envinfo inventory

Run `clitwy info --file envinfo.yaml --coverage --json` to check the inventory offline. The report prints counts only. Each usable record that maps to at least one bundled MCP or API launcher counts once. Several records can describe one provider, and an explicit command list can name several providers. The unmatched count includes records without usable metadata and records for custom launchers. The check ignores installed bindings and leaves the file unchanged.

Try the existing file directly with `--file`. Older inventories can key a record by a credential **variable name**. An explicit `cli` identifies a launcher. An unambiguous match to a reviewed variable name also connects the metadata to its service. When neither a launcher nor a variable binding resolves and the variable is unknown, the reader accepts a single exact bundled MCP name across the `mcp.servers[].catalog` lists. It ignores ambiguous lists. A canonical launcher record takes precedence for fields that it supplies.

```yaml
OPENAI_API_KEY:
  cli: mcx-openai-apik
  note: Use this integration for the text research project.
```

Keep API keys in your credential store. The metadata reader ignores the legacy `key` field. If one variable is shared by several services, key your note or cost by the exact launcher name to select the intended integration.
