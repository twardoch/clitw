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

## Replace opencli with clitwy

`clitwy opencli run` takes exactly what you would type after `opencli`, with the same input, output and exit codes.

```console
clitwy opencli run hackernews top --limit 3
clitwy opencli run browser open https://example.com --session demo
alias opencli='clitwy opencli run'
```

**It runs commands as given, including ones that change data.** For [checked mode](#checked-mode), which blocks writes, start with `--allow-write` or put `--profile` or `--json` before `opencli`.

It adds three things:

- **Installation.** If OpenCLI is missing, it is installed with `bun install --global @jackwener/opencli@^2.1.0`. If Bun is missing too, the [bun-wheel](https://pypi.org/project/bun-wheel/) package comes first, through uv or pip. With several copies on the machine, the newest 2.x from 2.1.0 is used. Without Node.js 20.18.1 or later, OpenCLI runs under Bun.
- **Profile checks.** A profile name that is not connected fails at once with the connected ones listed. With several profiles connected and none chosen, you are asked which to use. They can hold different accounts, so clitwy never guesses.
- **Advice.** When Chrome is unreachable, the message says whether to install the extension, open a certain Chrome profile or restart the daemon.

`clitwy opencli run --help` describes the wrapper. Use `clitwy opencli run help` for OpenCLI's own help.

### Set up Chrome

```console
clitwy opencli setup
clitwy opencli setup-extension --chrome-profile Work
clitwy opencli profiles
clitwy opencli use office --site github
clitwy opencli use office
```

`setup` installs what is missing and lists the connected profiles. If there are none, it opens the [extension's page](https://chromewebstore.google.com/detail/opencli/ildkmabpimmkaediidaifkhjpohdnifk) in Chrome and waits for it to connect. Chrome requires you to approve the installation yourself. `--chrome-profile` adds the extension to one more Chrome profile, by the name shown in Chrome. `setup --upgrade` installs the latest OpenCLI 2.x.

A profile is chosen in this order: `--profile` on the command, `OPENCLI_PROFILE`, `use NAME --site SITE`, `use NAME`, the only one connected.

### Use it from Python

```py
from clitwy.opencli import OpenCLI, OpenCLIError, ProfileError

client = OpenCLI()  # or OpenCLI("office")
try:
    stories = client.run("hackernews", "top", "--limit", "3").data
except ProfileError as exc:
    print("Choose one of", [p.name for p in exc.profiles])
except OpenCLIError as exc:
    print(exc.code, exc.message, exc.hint)
```

- `run(*args, profile=None, timeout=120, check=True)` returns `data`, `stdout`, `stderr` and `exit_code`. It never repeats a command. After a `TIMEOUT` error the outcome is unknown.
- `find_profile(*args, match=...)` runs a read-only command in each connected profile and returns the first whose data matches, such as the account that owns a project.
- `profiles()`, `connected()`, `remember(name, site=None)`, `setup_extension()` and `advice()` match the shell commands.
- `install()` and `find()` manage the installation. `OpenCLI(auto_install=False)` never installs anything.

## Shared installation

This section and the rest of the page describe the checked provider backend. OpenCLI requires Node.js 20.18.1 or later and npm. Install the site from **Catalog** or use the install command with `opencli:hackernews`. The 171 sites share a pinned runtime in npm's active **global prefix**. Set `npm_config_prefix` to a writable directory before starting clitwy if you want an isolated installation. Keep that setting for later runs, upgrades and removal. Changing `CLITWY_HOME` alone leaves the npm destination unchanged.

A compatible existing runtime can be reused. Removing the last registered site can remove the managed runtime. An independently installed runtime stays in place.

For an existing Bun installation, keep Bun’s bin directory on `PATH`. If npm’s global prefix lacks OpenCLI, clitwy looks past the OpenCLI desktop launcher for an executable symlink to a compatible `@jackwener/opencli` 2.x package. It runs that entry with Node. A newer compatible Bun installation is preferred to an older npm one. The fallback leaves Bun’s installation under your control.

## Sessions and writes

For browser-backed sites, use `setup-extension` to open the Chrome Web Store and check the extension. Sign in to the site in the selected browser profile. Map a clitwy profile to an OpenCLI profile with `--opencli-profile` when adding it.

The pinned inventory has 918 read and 308 write commands. clitwy checks the live adapter's access classification for reads too. For a deliberate change, put `--allow-write` immediately after `run`, before the site ID. Inspect the command and selected account first.

## Checked mode

`clitwy opencli run --allow-write SITE COMMAND`, `clitwy --profile NAME opencli run SITE COMMAND` and `clitwy --json opencli run SITE COMMAND` run installed plugins and user adapters through the checked backend. It confirms the command's access level, requires `--allow-write` for changes, uses the clitwy profile's stored environment and masks its secrets. `clitwy run opencli:SITE COMMAND` does the same for bundled sites.

## Local plugins with several sites

**OpenCLI 2.2 removed its plugin command.** Link the plugin's folder instead: `ln -s /path/to/plugin ~/.opencli/clis/NAME`. The `clitwy opencli plugin` steps below apply to OpenCLI 2.1.

Review the source before installation. OpenCLI loads plugin code during discovery. Run `clitwy opencli plugin install .` in a trusted, built plugin directory and keep it in place.

Use `clitwy opencli commands` to see the site, command and access level of each runtime addition. A single plugin can register several sites. Filter by exact site with `clitwy --json opencli commands example`. The list excludes bundled commands, ambiguous entries and unknown access levels. Discovery skips the browser health check.

For a site called `example`, use `clitwy profile add opencli:example work --opencli-profile office` to select an existing browser profile. Replace the sample names and run `clitwy --profile work opencli run example view --help` to inspect a read command. Each site has its own profile mapping.

OpenCLI 2.1 can skip an entry that delegates registration to a helper because it detects no top-level `cli(...)` call. If a site is missing, make a fresh staging copy of the plugin, including its manifests and helpers. In that copy, replace `entry.js` with the affected filename and run `esbuild entry.js --bundle --platform=node --format=esm --packages=external --outdir=compiled`. Copy the bundled file from `compiled/` over the matching entry in the staging copy only. Install from that directory and check `clitwy opencli commands example` again. Keep the staging directory and leave the original source untouched.

## Vexy billing and statements

Vexy is one optional JavaScript plugin. clitwy pins [1.0.4](https://github.com/vexyart/vexy-opencli-plugins/tree/9bcd15483a9f3adeccad9ba08f93b7f8995f1e6f): 228 commands across 85 sites, 225 reads and the three SaldeoSMART writes. Connect Browser Bridge to the Chrome profile you intend to use for billing.

clitwy packages an offline inventory of that revision. It lists every site and command with its access level and arguments without starting OpenCLI. The bundled provider catalog stays unchanged, and runtime discovery still decides what runs.

```sh
clitwy opencli vexy vexy-mellow
clitwy --json opencli vexy vexy-mellow
```

`clitwy opencli vexy` without a site lists all 228 commands. Python callers use `clitwy.api.vexy_commands("vexy-mellow")`.

1. Check `clitwy opencli plugin ls` for an existing `vexy` installation. For the pinned revision, extract the linked source to a persistent directory, review it and run `clitwy opencli plugin install .` there. No TypeScript build is needed. OpenCLI links the directory and may install dependencies in it.
1. Alternatively, `clitwy opencli plugin install github:vexyart/vexy-opencli-plugins` installs the current upstream branch. Use `clitwy opencli plugin update vexy` to update that installation. Remove either installation with `clitwy opencli plugin rm vexy`.
1. Run `clitwy opencli commands vexy-openai` and inspect `clitwy opencli run vexy-openai invoices --help`. The plugin name is `vexy`, while the site name includes the provider.
1. Choose a connected browser profile explicitly. Replace `office` with its alias in `clitwy profile add opencli:vexy-openai billing --opencli-profile office`. Check the signed-in account before running `clitwy --profile billing opencli run vexy-openai invoices`. Repeat the mapping for each site.

Each call is limited to 30 seconds unless the command waits longer. Readers with a `--timeout` argument, such as `vexy-aws invoices`, get their own limit plus 30 seconds. Wise and PayPal statement downloads get 90 seconds. Mellow `invoices` and `tasks` get 60 seconds and `invoice-pdf` gets 90.

`vexy-mellow` reads a client company account at Mellow: `invoices` lists invoices, reports and acceptance certificates, `tasks` lists tasks and `invoice-pdf` saves one listed document. It was written without a signed-in session, so check its first results against the site.

Sites offer different operations. Inspect `invoice-pdf --help` for the required reference and use an absolute output path in an existing directory. Keep signed links out of shell history by supplying `VEXY_INVOICE_URL` through a secret manager where supported. For Wise or PayPal, open `statement-page` with `--month YYYY-MM`, select the period manually and start `statement-download` before triggering the export in Chrome.

SaldeoSMART classifies `document-fill`, `contractor-add` and `contractor-update` as writes. Even a preview needs `--allow-write` before `vexy-saldeo`. That protection applies in [checked mode](#checked-mode) only. Inspect the command with `clitwy opencli run --allow-write vexy-saldeo document-fill --help`. **Passing `--apply=true` submits the change.** Check the site before retrying an uncertain outcome. Supply private contractor fields through `VEXY_SALDEO_PRIVATE`. Keep returned data, especially `automation-config`, out of logs. Discovery and help checks do not establish live portal support.

## Flow and GSC

[Flow](https://github.com/LingJingAI-Labs/opencli-plugin-flow/tree/96562531c1aa1ad8974cb027192d9bc9a4ac3ba0) and [GSC](https://github.com/lukeisontheroad/opencli-plugin-gsc/tree/e0042b21cb50550b635fdbaf1d302e13ee20afcc) are separate plugins, outside the 171 sites. The linked revisions contain TypeScript adapters. The following local installation used OpenCLI 2.1.0 and esbuild 0.28.2. It requires no browser sign-in.

1. Review the plugin source. A plugin executes code and can change an adapter's behaviour. Run `clitwy opencli plugin ls` and check for an existing `flow` or `gsc` installation before proceeding.
1. Extract each linked revision to a **new, persistent directory**, one per plugin. Keep the manifests and helper files. Leave the original checkouts and any existing plugin directories untouched.
1. In each copy, next to `opencli-plugin.json`, run `esbuild *.ts --format=esm --outdir=.` in a shell that expands wildcards. This writes JavaScript beside every top-level TypeScript file, including the shared helpers. Existing JavaScript with matching names can be overwritten.
1. From each compiled directory, run `clitwy opencli plugin install .`. Keep both directories in place because local installs use file URLs. Check `clitwy opencli plugin ls` for `flow` and `gsc`. Use the plugin subcommand's `update` or `rm` action to maintain installations.

Use the OpenCLI-specific run command for installed plugins and user adapters. For example, `clitwy opencli run flow models` lists Flow models and `clitwy opencli run gsc sites --help` inspects the GSC sites command.

Select a profile with `--profile work` before `opencli` to use an existing work profile. In checked mode, for a write such as Flow's `project-use`, put `--allow-write` between `run` and `flow`. The plugin command must appear in runtime discovery and match the live help. Unknown or inconsistent access remains blocked even with that flag.
