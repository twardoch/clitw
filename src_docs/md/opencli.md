---
this_file: src_docs/md/opencli.md
---

# OpenCLI sites and plugins

Inspect the Hacker News site adapter and its commands offline.

```sh
clitwy info opencli:hackernews
clitwy skill show opencli:hackernews
clitwy opencli plugin --help
clitwy opencli commands --help
clitwy opencli run --help
clitwy opencli setup-extension --help
```

## Shared installation

OpenCLI requires Node.js 20.18.1 or later and npm. Install the site from **Catalog** or use the install command with `opencli:hackernews`. The 171 sites share a pinned runtime in npm's active **global prefix**. Set `npm_config_prefix` to a writable directory before starting clitwy if you want an isolated installation. Keep that setting for later runs, upgrades and removal. Changing `CLITWY_HOME` alone leaves the npm destination unchanged.

A compatible existing runtime can be reused. Removing the last registered site can remove the managed runtime. An independently installed runtime stays in place.

For an existing Bun installation, keep Bun’s bin directory on `PATH`. If npm’s global prefix lacks OpenCLI, clitwy looks past the OpenCLI desktop launcher for an executable symlink to the pinned `@jackwener/opencli` 2.1.0 package. It runs that entry with Node. The fallback leaves Bun’s installation under your control.

## Sessions and writes

For browser-backed sites, use `setup-extension` to open the Chrome Web Store and check the extension. Sign in to the site in the selected browser profile. Map a clitwy profile to an OpenCLI profile with `--opencli-profile` when adding it.

The pinned inventory has 918 read and 308 write commands. clitwy checks the live adapter's access classification for reads too. For a deliberate change, put `--allow-write` immediately after `run`, before the site ID. Inspect the command and selected account first.

## Local plugins with several sites

Review the source before installation. OpenCLI loads plugin code during discovery. Run `clitwy opencli plugin install .` in a trusted, built plugin directory and keep it in place.

Use `clitwy opencli commands` to see the site, command and access level of each runtime addition. A single plugin can register several sites. Filter by exact site with `clitwy --json opencli commands example`. The list excludes bundled commands, ambiguous entries and unknown access levels. Discovery skips the browser health check.

For a site called `example`, use `clitwy profile add opencli:example work --opencli-profile office` to select an existing browser profile. Replace the sample names and run `clitwy --profile work opencli run example view --help` to inspect a read command. Each site has its own profile mapping.

OpenCLI 2.1 can skip an entry that delegates registration to a helper because it detects no top-level `cli(...)` call. If a site is missing, make a fresh staging copy of the plugin, including its manifests and helpers. In that copy, replace `entry.js` with the affected filename and run `esbuild entry.js --bundle --platform=node --format=esm --packages=external --outdir=compiled`. Copy the bundled file from `compiled/` over the matching entry in the staging copy only. Install from that directory and check `clitwy opencli commands example` again. Keep the staging directory and leave the original source untouched.

## Vexy billing and statements

[Vexy 0.1.0](https://github.com/vexyart/vexy-opencli-plugins/tree/8ba78f29a75f3c8b595fda5eab36bd5987d97fc5) is one optional JavaScript plugin. The tested revision adds 222 commands across 84 sites. The bundled catalog stays unchanged. Use OpenCLI 2.1.0 and connect Browser Bridge to the Chrome profile you intend to use for billing.

1. Check `clitwy opencli plugin ls` for an existing `vexy` installation. For the tested revision, extract the linked source to a persistent directory, review it and run `clitwy opencli plugin install .` there. No TypeScript build is needed. OpenCLI links the directory and may install dependencies in it.
2. Alternatively, `clitwy opencli plugin install github:vexyart/vexy-opencli-plugins` installs the current upstream branch. Use `clitwy opencli plugin update vexy` to update that installation. Remove either installation with `clitwy opencli plugin rm vexy`.
3. Run `clitwy opencli commands vexy-openai` and inspect `clitwy opencli run vexy-openai invoices --help`. The plugin name is `vexy`, while the site name includes the provider.
4. Choose a connected browser profile explicitly. Replace `office` with its alias in `clitwy profile add opencli:vexy-openai billing --opencli-profile office`. Check the signed-in account before running `clitwy --profile billing opencli run vexy-openai invoices`. Repeat the mapping for each site.

Sites offer different operations. Inspect `invoice-pdf --help` for the required reference and use an absolute output path in an existing directory. Keep signed links out of shell history by supplying `VEXY_INVOICE_URL` through a secret manager where supported. For Wise or PayPal, open `statement-page` with `--month YYYY-MM`, select the period manually and start `statement-download` before triggering the export in Chrome.

SaldeoSMART classifies `document-fill`, `contractor-add` and `contractor-update` as writes. Even a preview needs `--allow-write` before `vexy-saldeo`. Inspect the command with `clitwy opencli run --allow-write vexy-saldeo document-fill --help`. **Passing `--apply=true` submits the change.** Check the site before retrying an uncertain outcome. Supply private contractor fields through `VEXY_SALDEO_PRIVATE`. Keep returned data, especially `automation-config`, out of logs. Discovery and help checks do not establish live portal support.

## Flow and GSC

[Flow](https://github.com/LingJingAI-Labs/opencli-plugin-flow/tree/96562531c1aa1ad8974cb027192d9bc9a4ac3ba0) and [GSC](https://github.com/lukeisontheroad/opencli-plugin-gsc/tree/e0042b21cb50550b635fdbaf1d302e13ee20afcc) are separate plugins, outside the 171 sites. The linked revisions contain TypeScript adapters. The following local installation used OpenCLI 2.1.0 and esbuild 0.28.2. It requires no browser sign-in.

1. Review the plugin source. A plugin executes code and can change an adapter's behaviour. Run `clitwy opencli plugin ls` and check for an existing `flow` or `gsc` installation before proceeding.
2. Extract each linked revision to a **new, persistent directory**, one per plugin. Keep the manifests and helper files. Leave the original checkouts and any existing plugin directories untouched.
3. In each copy, next to `opencli-plugin.json`, run `esbuild *.ts --format=esm --outdir=.` in a shell that expands wildcards. This writes JavaScript beside every top-level TypeScript file, including the shared helpers. Existing JavaScript with matching names can be overwritten.
4. From each compiled directory, run `clitwy opencli plugin install .`. Keep both directories in place because local installs use file URLs. Check `clitwy opencli plugin ls` for `flow` and `gsc`. Use the plugin subcommand's `update` or `rm` action to maintain installations.

Use the OpenCLI-specific run command for installed plugins and user adapters. For example, `clitwy opencli run flow models` lists Flow models and `clitwy opencli run gsc sites --help` inspects the GSC sites command.

Select a profile with `--profile work` before `opencli` to use an existing work profile. For a write such as Flow's `project-use`, put `--allow-write` between `run` and `flow`. The plugin command must appear in runtime discovery and match the live help. Unknown or inconsistent access remains blocked even with that flag.
