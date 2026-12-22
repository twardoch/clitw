---
this_file: src_docs/md/automation.md
---

# Python API

Use the same Python environment as clitwy. The original `catalog` and `run` imports remain available at package level. The broader interface lives in `clitwy.api`.

## Find a provider offline

```python
from clitwy import catalog
from clitwy.api import search, info

assert "mcx-archive-wayback-api" in catalog("openapi")
assert search("countries")
print(info("graphql:countries"))
```

`catalog()` maps bundled MCP and OpenAPI launcher names to descriptions, excluding removed entries. Pass `"mcp"` or `"openapi"` to select one group. Use `search` for the merged catalog and `info` to inspect one match.

## Install and inspect a schema

```python
from clitwy import run
from clitwy.api import install

job = install("openapi:archive-wayback")
assert job.state == "succeeded", job.state
result = run("openapi:archive-wayback", ["--list", "--json"], capture=True)
assert result.exit_code == 0, result.stderr
assert any(op["name"] == "get-wayback-v1-available" for op in result.data)
```

Pass arguments as separate strings. By default `run` streams output and returns an exit code. With `capture=True` it returns a result with `stdout`, `stderr`, `exit_code` and `data` for parsed JSON. Use `profile=` for one account. Supply `allow_write=True` only for an intentional change on a backend that checks it.

## Run OpenCLI

`clitwy.opencli` runs any OpenCLI command, installs what is missing and helps to choose a Chrome profile. See [the OpenCLI guide](opencli.md#use-it-from-python).

## Manage installations

`install` and `uninstall` return jobs. Check the final state before relying on a change. Use `profiles` and `auth_status` to inspect accounts. The `check` function probes installed providers and may contact external services. Use `expose` with `dry_run=True` to preview [agent settings](exposure.md).
