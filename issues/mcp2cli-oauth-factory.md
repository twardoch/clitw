---
this_file: issues/mcp2cli-oauth-factory.md
---

# Allow an OAuth provider factory per invocation

Local issue draft for mcp2cli 3.9.0. Unsubmitted.

When a server advertises several scopes, the SDK can replace a caller's narrow scope during authorization. A client using HTTP Basic can also send client credentials in the form. Embedders need to customize the provider for a single endpoint.

Please accept an optional factory with the same arguments as `build_oauth_provider` on the Python invocation path. Default to the existing builder. Let a factory wrap that builder and return the configured auth object without replacing a module global.

A test should request one scope from a server advertising two, inspect the authorization URL and verify that the token request carries one authentication method. A second invocation without the factory should use the defaults, even if the first raised.

See [the current scoped replacement](../src/clitwy/backends/mcp2cli_adapter.py#L62-L103).
