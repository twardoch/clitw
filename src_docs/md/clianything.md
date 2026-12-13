---
this_file: src_docs/md/clianything.md
---

# CLI-Anything

Preview the GIMP harness installation without downloading packages or starting GIMP.

```sh
clitwy info cla:gimp
clitwy install cla:gimp --dry-run
```

The preview shows the package manager arguments, pinned Git revision and harness subdirectory. Install the desktop application separately and check the platform requirements in **Catalog**. Remove `--dry-run` when ready to install the harness. A successful harness install establishes only that the command is available.

## Read the catalog entry

Of 108 entries, 84 have automated installers, 19 require manual setup and five group tools into bundles. Follow the specific instructions for a manual entry. For a bundle, inspect its members and remove individual tools separately.

Depending on the record, clitwy delegates to uv, npm, Homebrew or Cargo. npm installs use the active global prefix. Set `npm_config_prefix` before starting the CLI or GUI if you need a separate writable location. Check the printed plan before proceeding. Upgrade and uninstall depend on the recorded installation.
