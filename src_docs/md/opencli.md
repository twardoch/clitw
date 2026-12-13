---
this_file: src_docs/md/opencli.md
---

# OpenCLI sites and plugins

Inspect the Hacker News site adapter and its commands offline.

```sh
clitwy info opencli:hackernews
clitwy skill show opencli:hackernews
clitwy opencli plugin --help
clitwy opencli run --help
clitwy opencli setup-extension --help
```

## Shared installation

OpenCLI requires Node.js 20.18.1 or later and npm. Install the site from **Catalog** or use the install command with `opencli:hackernews`. The 171 sites share a pinned runtime in npm's active **global prefix**. Set `npm_config_prefix` to a writable directory before starting clitwy if you want an isolated installation. Keep that setting for later runs, upgrades and removal. Changing `CLITWY_HOME` alone leaves the npm destination unchanged.

A compatible existing runtime can be reused. Removing the last registered site can remove the managed runtime. An independently installed runtime stays in place.

## Sessions and writes

For browser-backed sites, use `setup-extension` to open the Chrome Web Store and check the extension. Sign in to the site in the selected browser profile. Map a clitwy profile to an OpenCLI profile with `--opencli-profile` when adding it.

The pinned inventory has 918 read and 308 write commands. clitwy checks the live adapter's access classification for reads too. For a deliberate change, put `--allow-write` immediately after `run`, before the site ID. Inspect the command and selected account first.

## Flow and GSC

Flow and GSC are separate plugin repositories, outside the site count. Use the plugin subcommand's `install` action with a reviewed source or local checkout, `ls` to inspect installed plugins, `update` to refresh or `rm` to remove. A plugin executes code and can change an adapter's behaviour. Review plugins before granting access to a signed-in browser.

Use the OpenCLI-specific run command for installed plugins and user adapters. For example, `clitwy opencli run flow models` lists Flow models and `clitwy opencli run gsc sites --help` inspects the GSC sites command. These require the corresponding plugin. For TypeScript-only checkouts, compile the adapters to JavaScript in a separate copy before installing that directory.

Select a profile with `--profile work` before `opencli` to use an existing work profile. For a write such as Flow's `project-use`, put `--allow-write` between `run` and `flow`. The plugin command must appear in runtime discovery and match the live help. Unknown or inconsistent access remains blocked even with that flag.
