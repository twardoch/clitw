---
this_file: src_docs/md/openapi.md
---

# OpenAPI

Find the arguments for a Wayback Machine lookup without sending a URL to the archive. The schema ships with clitwy.

```sh
clitwy install openapi:archive-wayback
clitwy run openapi:archive-wayback --list --json
clitwy run openapi:archive-wayback get-wayback-v1-available --help
```

To query the live archive, replace `--help` with `--url` and a public URL. Read `archived_snapshots.closest.timestamp` and `url` in the response. An empty `archived_snapshots` means there was no matching capture.

## Fizen Company API

Use the [read-only Company API](https://fizen.com/docs#company-api) for your own company. Set `FIZEN_COMPANY_API_KEY` to the raw key from [Connections → API](https://company.fizen.com/connections/api). The launcher adds the Bearer prefix. No second token is required.

```sh
mcx install openapi:fizen-company
mcx run openapi:fizen-company --list
mcx run openapi:fizen-company transactions --help
```

The schema ships with mcx. Run `mcx run openapi:fizen-company accounts` to find account IDs, then `mcx run openapi:fizen-company balance --id ID`. The other commands are `transactions`, `transactions-search`, `spending`, `recurring-payments`, `forecast` and `invoices`.

## Fizen Open Banking

Use this [developer integration](https://company.fizen.com/developer) for clients who grant access to their bank data or initiate payments. Keep the company key out of `FIZEN_API_KEY`. This preset uses production credentials even if you have a separate sandbox account.

```sh
mcx info openapi:fizen
```

Run `mcx install openapi:fizen` to fetch the [Fizen schema](https://fizen.com/docs/openapi.json). See available commands with `mcx run openapi:fizen --list`. The current list omits the two bundle payment initiation routes.

The `mcx-fizen-apik` launcher targets production at `https://api.app.fizen.com`. Before making requests, set `FIZEN_API_KEY` for the `apiKey` header and `FIZEN_TOKEN` for the `token` header. [Fizen requires a registered source IP](https://fizen.com/docs) in production. To list banks that support account information, run `mcx run openapi:fizen banks-list --operation-type AIS`.

For browser sign-in, see [Fizen company accounts](mcp.md#fizen-company-accounts).

## Other schemas

```sh
clitwy openapi install --help
clitwy openapi try --help
```

Some installations fetch a public schema. For a provider tied to your deployment, supply its endpoint with `--base-url`. For a custom schema, use the OpenAPI installer with `--name`, `--spec` and `--base-url`. The spec can be a local file. Use a header reference such as `--auth-header 'Authorization:Bearer env:STATUS_API_TOKEN'` to keep credentials out of shell history.

A bulk install skips schemas that cannot be fetched, lack usable operations or need a tenant URL. A failed refresh keeps an existing working binding. Check the probe report to see whether it inspected a schema, contacted a live API or needs credentials.

Bundled launcher names end in `-api` for anonymous access, `-apik` for keys and `-apio` for OAuth tokens. See [profiles](profiles.md) for credential handling and [migration](migration.md) for older names.
