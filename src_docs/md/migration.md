---
this_file: src_docs/md/migration.md
---

# Upgrade from 2.x

The wheel now installs only `clitwy` and `mcx`. Individual `mcx-*` commands come from managed launchers. After upgrading, run the migration explicitly before relying on old command names. A command missing from PATH cannot trigger its own repair.

## Restore launchers

Keep the original state directory. Set `CLITWY_HOME` to your previous `CLITW_HOME` if you used a custom location. Without an override, clitwy reuses an existing `clitw` directory under the XDG data home and otherwise uses `clitwy`.

```sh
clitwy migrate --help
clitwy migrate --dry-run
```

Review the proposed names. Repeat without `--dry-run` to restore installed and previously exported commands. Use `--bin-dir` to choose the main destination. Keep it on PATH. If a destination is occupied or modified, inspect the conflict before retrying. Migration preserves unrelated commands. A second successful run should report no changes.

An existing 3.x launcher can request automatic repair with `--auto` when it detects unmigrated state or a missing private launcher. This does not import credentials.

## Import credentials separately

```sh
clitwy migrate --confirm --dry-run
```

With `--confirm` and **without** `--dry-run`, migration copies recognised MCP and OpenAPI keys into the secret store and links matching default profiles. It retains existing conflicting settings and keeps `credentials.json` for older consumers. Protect that file as before. Check the [profile](profiles.md) and test the intended account before retiring any old setup. Automatic repair and confirmation cannot be combined.

An explicit `CLITWY_DOTENV` file can still override imported values. The probe-only variables `ADYEN_API_KEY`, `MAILCHIMP_API_KEY`, `AZURE_COGNITIVE_API_KEY` and `ZILLIZ_API_KEY` stay in `credentials.json` because those OpenAPI providers require tenant-specific endpoints.

## Update scripts

Replace `tw-groups` and `tw-doctor` with the corresponding subcommands of `clitwy`. Switch `mcxadmin-auth` and `mcxadmin-oauth` to the auth and OAuth commands. For `mcxadmin-build-mcp` and `mcxadmin-build-openapi`, use the appropriate installer and check its export destination. These compatibility aliases are scheduled for removal in 3.1.

Use `CLITWY_HOME`, `CLITWY_DOTENV`, `CLITWY_MCP_NONINTERACTIVE` and `CLITWY_MCPROXY_DIR` in place of their `CLITW_` equivalents. Remove the old names after updating your environment to avoid conflicting settings. Personal `envinfo.yaml` and `catalog.yaml` files use the platform data directory for `com.twardoch.clitwy`. Each missing file falls back to its original location under `com.twardoch.clitw`.
