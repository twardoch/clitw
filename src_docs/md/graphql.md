---
this_file: src_docs/md/graphql.md
---

# GraphQL

The Countries provider looks up countries, continents, currencies and languages. Registering the public endpoint works offline.

```sh
clitwy install graphql:countries
clitwy status graphql:countries
```

For live schema discovery, open **Countries** in **Catalog** and choose **Discover tools**. In the CLI, pass `--list --json` after the provider ID in a run. mcp2cli introspects the configured endpoint and turns fields into commands. If introspection fails, check network access and whether the server permits it.

Use the operation's help to inspect parameters before submitting a query. An installation receipt identifies the endpoint. It says nothing about current connectivity or whether the server has changed its schema.
