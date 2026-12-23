---
this_file: PLAN.md
---

# clitwy 3: plan for a CLI and MCP hub

## 0. Scope in one sentence

clitwy 3 installs, authenticates, configures and exposes command-line tools and MCP servers from five technology families (mcp2cli MCP and OpenAPI, opencli, the thenavidm connectors and CLI-Anything) to the user's shell, to Python and to coding agents, and it is administered from the CLI or from a local web GUI.

Out of scope, unless the user asks: telemetry or analytics in clitwy itself, a hosted or multi-user server, a desktop wrapper (Electron or Tauri), rewriting or forking mcp2cli, opencli, Slipway or CLI-Anything, and redistributing upstream provider implementations. The wheel includes the two licensed browser libraries in ADR-8.

______________________________________________________________________

## Qualification and remaining work

The issue 102 implementation is on `main`. Treat the phase descriptions below as the design record. See [TODO.md](TODO.md) for individual acceptance checks and [WORK.md](WORK.md) for runs and limitations.

- L11-10 still needs a CLI equivalent for cancelling an in-memory GUI job. Confirm cancellation in the issuing server session, reject unknown jobs and preserve loopback authentication before offering a copyable command.
- L12-10 and L14-05 require green hosted runs on macOS, Linux and Windows. The Windows job runs the full offline suite, installed examples and the browser suite. `test_groups_unix_socket_get_and_patch` is skipped there: Python on Windows has no Unix socket server.
- L14-02 needs automated coverage of the inline plugin instructions as well as the fenced examples. The pinned Flow, GSC and Vexy installs and commands have separate local verification.
- L15-04 remains open for consistent first paint under 300 ms. The security, interaction and accessibility reviews passed. Repeat the browser timing check without concurrent builds.
- Release remains a separate decision. Recheck the version from the requested Git tag and rerun the wheel audit before publishing.

## 1. Where we start

### 1.1 clitwy 2.0.1 baseline

Facts from the survey of `src/clitwy` (about 6,200 lines, 19 test files, about 185 tests):

- **Purpose.** It turns MCP servers (140 catalog entries) and OpenAPI descriptions (258 entries, 236 with a base URL) into `mcx-*` commands. It does this through mcp2cli 3.9.0, pinned exactly.
- **CLI.** `cli.py` routes by hand on `args[:1]`. There are 13 separate argparse parsers, and the argparse tree is used only for help.
- **Execution.** `clitwy run` starts the launcher in a subprocess. The launcher starts Python. For OpenAPI it then `execve`s again, and the call ends in `mcp2cli._main_impl` or `mcp2cli.main()`. The Python API (`api.run`) returns only an exit code.
- **State.** `CLITW_HOME` (default `~/.local/share/clitw`, the old name) holds:
  - `bin/` launchers
  - `registry/baked.json`: mcp2cli's bake format plus a `clitw_mcp` pin and SHA
  - `registry/openapi.json`, `uninstalled.json` and `*-exports.json`
  - `openapi/<name>/<sha>.json` spec snapshots
  - `cache/mcp2cli/oauth/<hash>/`: plaintext OAuth tokens
  - `credentials.json`: plaintext, 0600
- **Catalogs.** Four parallel files keyed by `mcx-*` name, none with a schema: `mcp/catalog.json`, `openapi/catalog.json`, `health_catalog.json` and `services.yaml`.
- **Packaging.** `hatch_build.py` emits about 380 console scripts. That is a second export mechanism (`builders.py` symlinks plus an exports ledger) next to the launchers in `CLITW_HOME/bin`, so there are three ways to reach one provider.
- **Coupling.** clitwy uses mcp2cli private functions (`_main_impl`, `_split_at_subcommand`, `_build_main_parser`, …) and monkeypatches `build_oauth_provider`, `resolve_refs` and the SDK's `streamable_http_client`. This is why the pin is exact.
- **Provider quirks in core code.** Higgsfield (`mcp/sse.py`), DocuSign (`openapi/references.py`, `native.py`) and LMNT (`openapi/upgrade.py`).
- **Legacy names.** `clitw`, `tw`, `mcxadmin-*`, `tw-*`, `CLITW_*`, `MCX_MCP_NONINTERACTIVE` and `com.twardoch.clitw`, referenced from 17 modules.
- **Duplication.** `atomic()` exists three times. `baked.json` is read from 8 or more modules. Install, probe and try logic is duplicated between MCP and OpenAPI, and inventory logic between doctor, health and service_info.
- **Work in flight.** The `clitwy check` health work is uncommitted: `health.py`, `health_probes.py`, `health_legacy.py`, `health_catalog.json` and changes to `cli.py`, the catalogs, the tests and the docs. The plan starts from this working tree as it is.

### 1.2 The four upstream technologies

|                      | mcp2cli (already used)                                                        | opencli                                                                                                                                                          | thenavidm                                                                                                                                           | CLI-Anything                                                                                                                                                        |
| -------------------- | ----------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| What                 | Python. Turns MCP (stdio/HTTP/SSE), OpenAPI and GraphQL into a CLI at runtime | Node/TS npm `@jackwener/opencli` 2.1.0. Turns 171 sites into 1,226 commands through the user's logged-in Chrome (MV3 extension plus a daemon on 127.0.0.1:19825) | 39 connector repositories with varying CLI and MCP capabilities, most built on the closed-over framework `@thenavidm/slipway` 0.1.x                 | Python (Click) "agent harnesses" for GUI apps (`cli-anything-<app>`, 69 in-repo), plus a public registry of 24 third-party CLIs, 5 "matrix" workflows and `cli-hub` |
| Runtime              | Python ≥3.12 (in-process)                                                     | Node ≥20.18.1, Chrome or another Chromium browser with the extension                                                                                             | Node ≥22 via `npx -y @thenavidm/<x>-mcp-cli`. One Go repo (whatsapp) and one Python repo (instagram)                                                | Python ≥3.10. The real app (GIMP, Blender, …) installed separately. Some entries need npm or cargo                                                                  |
| Catalog              | ours                                                                          | `opencli list --catalog -f json`, static `cli-manifest.json`                                                                                                     | none; scrape `package.json`, `desktop-extension/manifest.json` `user_config` and `SKILL.md` frontmatter                                             | `registry.json` (79), `public_registry.json` (24), `matrix_registry.json` (5)                                                                                       |
| Machine contract     | in-process                                                                    | `-f json` envelope `{ok,data}` / `{ok:false,error:{code,message,hint}}`. Exit codes 0/1/2/66/69 (bridge)/75/77 (auth)/78/130                                     | `--agent` compact JSON. Errors as JSON on stderr. Exit codes 0/1/2/3/4 (auth)/5/7 (rate limit)/10 (unconfigured). `tools`, `schema <cmd>`, `doctor` | `--json` on every harness, REPL otherwise. Backend detection via `utils/<app>_backend.py`                                                                           |
| Auth                 | OAuth (PKCE, client credentials), headers, `env:`/`file:` secrets             | No tokens. The session is a Chrome profile (`--profile`, `OPENCLI_PROFILE`), site `login` commands and `auth status -f json`                                     | `<SVC>_*` env vars. Multi-account JSON env vars. Loopback OAuth for about 8 services, with tokens in ad-hoc `~/.<svc>-mcp*/` files                  | Mostly none (local apps). Some web services take keys                                                                                                               |
| Skills               | static `skills/mcp2cli/SKILL.md`                                              | `opencli skills list\|read -f json`. 4 shipped skills. Plugins can carry skills                                                                                  | `SKILL.md` at the root of 38 repos                                                                                                                  | 71 canonical `skills/cli-anything-<app>/SKILL.md`, a meta-skill and matrix skills                                                                                   |
| Agent config writers | `bake install`                                                                | none                                                                                                                                                             | Slipway `install claude-code\|codex\|cursor\|vscode\|gemini\|claude-desktop`                                                                        | `cli-hub` installs into its own interpreter. Plugins for Claude Code, Codex and Cursor                                                                              |
| License              | MIT                                                                           | Apache-2.0                                                                                                                                                       | 20 MIT, 12 AGPL-3.0-or-later and 7 AGPL-3.0                                                                                                         | Root Apache-2.0, but package metadata says MIT                                                                                                                      |
| Main risks           | private API, pinned 3.9.0                                                     | Chrome extension can't be installed automatically; fixed port; adapters break as sites change; broad extension permissions; write commands                       | single maintainer, rapid major versions, Slipway not visible; AGPL; competing config writers; read output is mostly "tagged text"                   | `install_cmd` strings are run through a shell; telemetry on by default in cli-hub; shared `cli_anything` namespace; heavy app dependencies, often Linux-only        |

Vendor paths are references only. `vendor/` is git-ignored, and `vendor/opencli` and `vendor/thenavidm` are **symlinks into another repository** (`fontlab-zooco/vendor/…`). Runtime code, tests and CI must never read `vendor/`. Catalog data derived from these sources is generated by a refresh script at pinned upstream commits and committed under `src/clitwy/catalog/`.

______________________________________________________________________

## 2. Architecture decisions

These are ADR-style decisions. Each is recorded later as `src_docs/md/adr/NNN-*.md`.

**ADR-1. One provider model, many backends.**
Every installable thing is a `Provider` record in one validated catalog. Each provider names a `backend` that knows how to detect, install, upgrade, uninstall, authenticate, run and expose it. Backends:

| backend id    | covers                                                                                                     | integration                                                        |
| ------------- | ---------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| `mcp`         | remote and stdio MCP servers (existing)                                                                    | in-process mcp2cli through `clitwy.backends.mcp2cli_adapter`       |
| `openapi`     | OpenAPI and Swagger specs (existing)                                                                       | same adapter                                                       |
| `graphql`     | GraphQL endpoints (new, cheap)                                                                             | same adapter (`--graphql`)                                         |
| `opencli`     | opencli sites, adapters and plugins                                                                        | subprocess `opencli … -f json`                                     |
| `navidm`      | thenavidm connectors (MCP server plus CLI)                                                                 | subprocess `npx`, or a globally installed binary in `--agent` mode |
| `clianything` | CLI-Anything harnesses and the public registry                                                             | `uv tool install` per tool, then subprocess `--json`               |
| `local`       | any local stdio MCP executable or plain CLI the user registers (generalises today's `mcp install --stdio`) | subprocess                                                         |

Nothing imports opencli, Slipway or CLI-Anything code. Python-side coupling exists only to mcp2cli, and only inside one adapter module (ADR-5).

**ADR-2. One catalog schema, generated third-party sections.**

- `src/clitwy/catalog/` holds:
  - `providers.json`: the merged, validated catalog
  - `sources/{mcp,openapi,opencli,navidm,clianything}.json`: generated or curated per source
  - `pricing.yaml`: from `services.yaml`
  - `health.json`: from `health_catalog.json`
- A Pydantic model validates the catalog at build time (a test) and at load time (fail loud).
- A user overlay in the platformdirs data dir adds notes, tags, prices and custom providers. It generalises today's `envinfo.yaml`.
- The importers under `scripts/importers/` read Git objects pinned by `src/clitwy/catalog/pins.toml`. Merge the provider records with `uv run python scripts/convert_catalog.py`. The wheel audit checks the source, revision or version and generation date of every entry.

**ADR-3. Secrets, profiles and env vars live in clitwy.**

- A **secret** is a value held in the OS keyring (`keyring`). The fallback is today's 0600 JSON file, keeping its ownership and symlink checks.
- A **profile** is a named set of bindings for one provider: env var names mapped to secret refs or literals, OAuth token sets, opencli Chrome profile names, and backend options. Each provider has a default profile. Profile names are free text (`work`, `personal`, …).
- **Env scopes**, resolved in this order: process env, then explicit `--env-file`, then profile, then global clitwy env, then the catalog default. This is a superset of today's precedence (env, dotenv, `credentials.json`), so nothing changes for existing setups.
- **OAuth tokens** for mcp2cli keep mcp2cli's `FileTokenStorage` layout. clitwy points `MCP2CLI_CACHE_DIR` at a per-profile directory. A later TODO can swap in a keyring-backed `TokenStorage` subclass through the adapter.
- **opencli auth** is a Chrome profile plus the site `login` commands, never tokens. clitwy records which opencli profile a clitwy profile uses and reports `opencli auth status -f json`.
- **thenavidm OAuth** tokens stay where each tool writes them. clitwy records their location as per-provider metadata, for status and for `logout`. Env-var credentials are injected from clitwy secrets at launch time.
- Secrets are **never** written in plaintext into agent configs (ADR-6).

**ADR-4. A service layer under every surface.**
`clitwy.services.*` are plain Python functions that return typed results. The CLI, the Python API, the web GUI and the agent-config writer all call these functions. They never shell out to `clitwy`. Long operations (install, bulk auth checks) return a `Job` that streams log events. The CLI renders these events with Rich. The GUI streams them over SSE.

**ADR-5. Isolate the mcp2cli coupling.**

- Every private mcp2cli symbol and every monkeypatch moves into `clitwy/backends/mcp2cli_adapter.py`.
- Contract tests pin the exact signatures and behaviours that clitwy relies on for 3.9.0.
- Upgrading mcp2cli means editing one module and rerunning the contract tests.
- We do not fork or rewrite mcp2cli. Upstream PRs for public hooks (OAuth provider factory, ref resolver, configurable directories) are a separate TODO.
- Provider quirks move to `clitwy/quirks/` (`higgsfield.py`, `docusign.py`, `lmnt.py`). Each one is registered against provider ids, so core code carries no provider names.

**ADR-6. clitwy owns the agent configs and skills it writes.**

- clitwy does not delegate to Slipway `install <client>`, `cli-hub` or the CLI-Anything plugins. They write configs themselves and would conflict with clitwy.

- `clitwy.agents.<client>` adapters read and write each agent's MCP config and skills directory:

  - Writes are idempotent and tagged with a `clitwy` marker, with a timestamped backup and a `--dry-run` unified diff.
  - clitwy removes only entries it created.

- Agent MCP entries point at a **clitwy launcher shim** (`clitwy serve <provider> [--profile P]`). The shim resolves secrets at spawn time, so configs hold no secrets.

- For remote HTTP MCP providers, the entry uses the agent's native URL form when the agent supports env-var interpolation for headers. Otherwise clitwy writes a stdio bridge entry through the shim.

- **Config paths and formats are verified against current agent documentation** before implementation (TODO lane L8). The agent list: Claude Code, Claude Desktop, Codex CLI, Cursor, Gemini CLI, VS Code (Copilot), Windsurf and OpenCode. Each is pluggable.

- **Exposure modes** for each provider and agent pair:

  - `mcp`: a config entry
  - `skill`: a SKILL.md that teaches the CLI
  - `both`
  - `none`

  Skills come from the upstream SKILL.md (opencli, thenavidm, CLI-Anything) or are generated from discovery (mcp2cli backends: tool list, help and auth notes).

**ADR-7. One command tree, one launcher mechanism.**

- One CLI framework replaces the hand-written router and the 13 parsers. **Recommendation: Typer**, which is Click-based, has good help and completion, and gives `CliRunner` for tests. Validate this before committing (TODO L10-01).
- The about 380 wheel console scripts are dropped in 3.0. Installed providers get a generated shim in the bin dir (`mcx-<name>` or the upstream binary name), and each shim execs `clitwy run <name>`. `clitwy` itself stays the only console script, with `mcx` kept as an alias.
- `clitwy migrate` regenerates shims for every name the user had installed, so `mcx-*` commands keep working.

**ADR-8. A local web GUI in the same Python package.**

- `clitwy gui` (extra `clitwy[gui]`) starts a localhost server and opens the browser.
- ADR-012 selects Starlette, Uvicorn and server-rendered Jinja templates. The wheel includes htmx and Alpine CSP with their licenses. No Node build is needed for the GUI. Local macOS startup and browser timings are in WORK.md. Windows and Linux remain CI targets.
- **Security:**
  - The server binds to 127.0.0.1 only and uses a random per-launch token passed in the opened URL and stored in a cookie.
  - It checks the Origin and Host headers and requires CSRF tokens on POST.
  - Secret values are never shown back in full: the GUI shows a masked value with a reveal action.
  - There is no remote mode.
- **Long work** runs as a job with SSE log streaming. The GUI can be closed and reopened while a job runs. Jobs are kept in memory and logged to `state/jobs/`.

**ADR-9. State directory and naming.**

- **State directory resolution:**
  1. `CLITWY_HOME`
  1. `CLITW_HOME`, kept for compatibility
  1. an existing `$XDG_DATA_HOME/clitw`, used in place and never moved
  1. otherwise `$XDG_DATA_HOME/clitwy`
- **Registries.** All registry access goes through `clitwy.core.registry`, which owns atomic writes and the filelock. `baked.json` keeps its mcp2cli-compatible shape because the mcp2cli runtime reads it.
- **Names.** New env vars are `CLITWY_*`, and their old `CLITW_*` forms are read with a deprecation note. The platformdirs id moves to `com.twardoch.clitwy`, with a read fallback to `com.twardoch.clitw`. `mcxadmin-*` and `tw-*` become hidden aliases for one minor release, then are removed.

**ADR-10. Treat registry data as untrusted.**

- Remote or vendored install commands are never passed to a shell. Each backend builds an argv from structured fields:
  - CLI-Anything harness: `uv tool install "git+https://github.com/HKUDS/CLI-Anything.git@<pinned-sha>#subdirectory=<app>/agent-harness"`.
  - Public registry entries: an allowlist of package managers (`npm`, `uv`, `pipx`, `brew`, `cargo`), with the package name validated by a regex.
- Write-capable commands are gated:
  - opencli `access: write` adapters need `--allow-write` or a per-profile permission.
  - thenavidm tools inherit `<SVC>_READ_ONLY` and `<SVC>_CONFIRM` from the profile, and read-only is the default when an agent exposure is created.
- Any `cli-hub` invocation, if one ever happens, runs with `CLI_HUB_NO_ANALYTICS=1`.

______________________________________________________________________

## 3. Target package layout

```
src/clitwy/
  __init__.py  __main__.py  __version__.py
  core/            # no I/O beyond the filesystem; no backend knowledge
    models.py      # Provider, Binding, Profile, SecretRef, Exposure, InstallState, Job, Result (Pydantic)
    catalog.py     # load/merge/validate catalog + user overlay; search; tags
    registry.py    # installed state (wraps baked.json, openapi.json, exports, uninstalled) + locking
    paths.py       # ADR-9 resolution; bin dir; per-profile dirs
    fsutil.py      # atomic write, backup, safe permissions (replaces 3 copies)
    procs.py       # subprocess runner: timeouts, env scoping, JSON envelope parsing, exit-code mapping
    jobs.py        # Job, event stream, in-memory registry, log persistence
    errors.py      # typed errors -> exit codes and HTTP status
  secrets/
    store.py       # SecretStore protocol; KeyringStore; FileStore (0600 JSON, migrated from credentials.py)
    profiles.py    # profile CRUD, default profile, env resolution (ADR-3 precedence)
    envfiles.py    # dotenv import/export, --env-file handling
    oauth.py       # per-profile mcp2cli token dirs; status; logout; refresh (from mcp/oauth.py)
  backends/
    base.py        # Backend protocol + registry of backends
    mcp2cli_adapter.py   # the ONLY module touching mcp2cli internals (ADR-5)
    mcp.py  openapi.py  graphql.py  local.py
    opencli.py  navidm.py  clianything.py
  runtimes/        # prerequisite detection + guided install hints
    node.py  uv.py  chrome.py  apps.py   # apps.py: CLI-Anything backing-app detection map
  quirks/          # provider-specific patches registered by provider id
    higgsfield.py  docusign.py  lmnt.py
  agents/
    base.py        # AgentClient protocol: detect, read, plan(diff), apply, remove, skills_dir
    claude_code.py  claude_desktop.py  codex.py  cursor.py  gemini.py  vscode.py  windsurf.py  opencode.py
    skills.py      # skill sources (upstream SKILL.md, generated), install/link/remove per agent
    shim.py        # `clitwy serve` stdio launcher / HTTP bridge used by agent entries
  services/        # application layer (ADR-4); typed in, typed out
    catalog_service.py  install_service.py  auth_service.py  profile_service.py
    agent_service.py    health_service.py   run_service.py   migrate_service.py
  health/          # current health.py / health_probes.py split; legacy reader moves to migrate/
  migrate/         # legacy.py (health_legacy), upgrade.py (openapi upgrade), names.py, state.py
  cli/
    app.py         # Typer root; global flags (--json, --md, --home, --profile, --verbose)
    commands/      # catalog, search, info, install, uninstall, upgrade, run, serve, auth, profile,
                   # secret, env, agent, skill, check, doctor, groups, migrate, gui
    render.py      # Rich tables, Markdown, JSON
  gui/
    server.py      # app factory, token auth, CSRF, origin check, browser launch
    routes/        # dashboard, catalog, provider, profiles, secrets, agents, skills, jobs, settings
    templates/     # Jinja
    static/        # htmx, alpine, css (vendored, versioned, license files kept)
  api.py           # public Python API, re-exporting services with stable names
  catalog/         # data: providers.json, sources/*.json, pricing.yaml, health.json, pins.toml
scripts/
  convert_catalog.py    # curated MCP and OpenAPI records and merged catalog
  importers/            # opencli.py, navidm.py, clianything.py
```

Each module stays under about 200 lines. When a backend grows past that, it becomes a subpackage (`backends/opencli/{catalog,install,auth,run}.py`).

______________________________________________________________________

## 4. Core contracts (wave 0, before any parallel work)

### 4.1 `Provider` (catalog record)

```text
id: str                       # canonical slug, e.g. "mcp:octen", "opencli:hackernews", "navidm:bluesky", "cla:gimp"
name: str                     # display name
backend: Literal["mcp","openapi","graphql","opencli","navidm","clianything","local"]
kind: set[Literal["cli","mcp"]]            # what it can be exposed as
description, homepage, docs, tags[], category
license: str | None           # SPDX; required for third-party sources
source: {origin, commit|version, generated_at}
auth: list[AuthMethod]        # none | api_key(env) | oauth(mcp2cli|loopback-tool) | browser_session(opencli) | custom
settings: list[Setting]       # env var name, description, secret: bool, required: bool, default
requires: list[Requirement]   # runtime (node>=22, chrome+extension, uv), app (gimp), platform (macos|windows|linux)
access: Literal["read","write","mixed"] | None
install: BackendSpecific      # discriminated union per backend (spec url, npm pkg, git subdir, …)
skills: list[SkillSource]     # upstream path/url/command, or "generated"
launchers: list[str]          # exported names (mcx-*, upstream bin names)
legacy_names: list[str]       # for migration and resolution
pricing, health               # joined from pricing.yaml/health.json
```

### 4.2 `Backend` protocol

```text
id: str
available() -> RuntimeReport                       # prerequisites present? (node, chrome, uv, app)
catalog_import(pin) -> list[Provider]              # read bundled backend records
status(provider, profile) -> InstallState          # installed?, version, auth state, health hints
install(provider, opts) -> Job
upgrade(provider, opts) -> Job
uninstall(provider, opts) -> Job
auth_logout(provider, profile, opts) -> Job
auth_refresh(provider, profile, opts) -> Job
auth_login(provider, profile, opts) -> Job         # interactive flows run in a terminal or the GUI
auth_status(provider, profile) -> AuthState
run(provider, profile, argv, *, capture: bool) -> RunResult    # exit code + parsed JSON if any
serve_command(provider, profile) -> ServeSpec      # how an agent should launch it as MCP (if kind has "mcp")
skill(provider) -> SkillDoc | None                 # upstream or generated
```

### 4.3 `SecretStore`, `Profile`, `Job`

- `SecretStore`: `get(ref)`, `set(ref, value)`, `delete(ref)` and `list(prefix)`. Refs look like `clitwy/<provider>/<profile>/<ENV_NAME>`.
- `Profile`: `{provider_id, name, env: {NAME: SecretRef|literal}, oauth_dir, opencli_profile, options}`. `resolve_env(provider, profile, extra_env_file)` returns the merged env, together with a redaction list.
- `Job`: `{id, kind, provider_id, state, started, finished, events[]}`. Events are `log`, `progress`, `prompt` (for interactive steps) and `result`.

These three contracts plus `Provider` and `Backend` are the only shared surface between lanes. Changing them after wave 0 needs a short ADR amendment.

______________________________________________________________________

## 5. Phases

Each phase ends with every test passing, a Ruff-clean tree, a strict docs build, and an entry in `WORK.md`. Phases 3–7 run in parallel lanes once phase 2 has landed.

### Phase 0: baseline and guardrails (verified)

1. Finish, verify and commit (when the user asks) the in-flight `clitwy check` work. Record the test count as the baseline.
1. Capture 2.x golden baselines (help, JSON/Markdown output, Python API, console-script list) before any refactor (L0-09).
1. Rewrite the stale `AGENTS.md` to match reality: package exists, how to test, vendor policy, symlinked vendors.
1. Add `src_docs/md/adr/` with ADR-1 to ADR-10 from §2.
1. Add pytest markers `network`, `node`, `chrome`, `agents`, `gui` and `slow`. The default run is offline.
1. Create `pins.toml` with the current upstream commits: opencli `249b403` and its Flow and GSC plugin repositories, CLI-Anything `34f5195`, mcp2cli `3.9.0`, and each thenavidm repo's HEAD.

### Phase 1: core contracts and infrastructure

Wave 0 verified the models, errors and protocols. Wave 1 implements the remaining infrastructure.

1. `core/fsutil.py` and `core/procs.py`.
1. `core/catalog.py`, which converts the existing four catalogs into `providers.json` and `sources/{mcp,openapi}.json` without losing any field. A round-trip test checks that every existing entry is still present, with the same auth, URL, probe and pricing.
1. FileStore and keyring implementations of the secret-store protocol.
1. Job registry and streaming in `core/jobs.py`.

### Phase 2: refactor the existing core onto the contracts

1. **mcp2cli adapter.** Move every private call and monkeypatch into `backends/mcp2cli_adapter.py`, and add contract tests.
1. **Backends.** Port `mcp/*` → `backends/mcp.py`, `openapi/*` → `backends/openapi.py` and `mcp install --stdio` → `backends/local.py`. Merge the duplicated install, probe and try code into shared helpers.
1. **Registry.** `core/registry.py` replaces direct `baked.json` and `openapi.json` reads in 8 or more modules.
1. **Quirks.** Move Higgsfield, DocuSign and LMNT into `quirks/`.
1. **Health.** Split `health.py` into `health/` and register its probes through the catalog's `health` section. Move `health_legacy.py` to `migrate/legacy.py`.
1. **CLI.** Build the Typer command tree with the existing commands and flags: `catalog`, `search`, `info`, `openapi install|try`, `mcp install|try|login`, `auth`, `check`, `uninstall`, `run`, `groups`, `doctor`. Golden help-output tests protect the user-facing flags.
1. **Launchers.** Install shims through `core/registry` plus `cli/commands/install.py`, and stop generating wheel console scripts. Keep a compatibility path: `clitwy migrate` regenerates shims. `hatch_build.py` keeps only `clitwy` and `mcx`.
1. **Python API.** `api.run(..., capture=True)` returns a `RunResult` with stdout, stderr, exit code and parsed JSON. `catalog()`, `integration()` and the plain `run()` keep their current signatures.

Exit criterion: the existing behaviour suite passes unchanged, apart from intended help-text changes. A fresh install and run of `mcx-crates-io-apik`, `mcx-archive-wayback-api` and one OAuth MCP provider works from an isolated wheel.

### Phase 3: secrets, profiles, env vars, OAuth

1. `KeyringStore` with an automatic fallback to FileStore. On a headless Linux system with no keyring backend, clitwy warns once and uses the file store. Add `clitwy secret {set,get --reveal,rm,ls}`.
1. Profiles: `clitwy profile {ls,add,rm,use,show,copy}` and `--profile` on `run`, `serve`, `auth` and `check`.
1. Env: `clitwy env {show,set,unset,import <dotenv>,export}`, per profile and global. Output is masked by default.
1. OAuth: per-profile mcp2cli token dirs; `clitwy auth login|logout|status|refresh <provider> [--profile]`; `auth --list` keeps working. Spike a keyring-backed `TokenStorage` through the adapter, behind a flag.
1. Migration: import `credentials.json` into the default profiles. The import is non-destructive and keeps the file until the user confirms.

### Phase 4: new backends (parallel lanes L4, L5, L6, plus L7 runtimes)

**opencli (`backends/opencli.py`)**

- **Prerequisites:** Node ≥20.18.1 (`runtimes/node.py`); Chrome, Edge, Brave or Arc; the extension, checked through `opencli doctor -f json` (`extensionConnected`, `extensionVersion`); daemon port 19825 free or owned by opencli.
- **Install and upgrade:**
  - clitwy runs `npm i -g @jackwener/opencli@<pinned>`, or an equivalent with the user's npm prefix.
  - Resolve the npm binary explicitly. A pre-existing OpenCLIApp shim may own the same command name.
  - The extension is a guided step: clitwy opens the Chrome Web Store page (id `ildkmabpimmkaediidaifkhjpohdnifk`) and polls `doctor` until the extension is connected.
  - `CDP_ENDPOINT` is offered for headless use.
- **Catalog:** a build-time import from `cli-manifest.json` at the pin produces one provider per **site**. Commands stay as sub-entries with `access`, `strategy`, `args` and `columns`, which keeps the catalog small. Try `opencli list --catalog -f json` for builds supporting it. On a reported unknown option, page through `opencli list --limit 100 --offset N -f json` using `data.nextOffset`. Treat runtime-only commands as untrusted until their access level is known.
- **Plugins:** `clitwy opencli plugin {install,ls,rm,update}` maps to upstream `install`, `list`, `uninstall` and `update`, and `plugins.lock.json` is read for status. Use `clitwy opencli run SITE COMMAND` for installed plugin commands, including Flow and GSC. Check the runtime listing against live help and require explicit permission for writes.
- **Auth:** `auth_status` runs `opencli auth status -f json`. `auth_login` runs the site's `login` command in a visible browser, with `--profile` mapped from the clitwy profile. Exit code 77 maps to `AuthRequired`, and 69 maps to `BridgeUnavailable`, which leads to a `doctor` hint.
- **Run:** `clitwy run opencli:<site> <cmd> …` executes `opencli <site> <cmd> -f json`. clitwy parses the envelope and refuses `access: write` commands unless they are allowed.
- **Exposure:** opencli has no MCP server, so exposure is `skill` only. Its upstream skills come from `opencli skills read -f json`. A per-site generated skill lists the commands.
- **Risks handled:** a fixed version pin; exit codes surfaced in the error; a port-collision diagnosis in `doctor`; npm postinstall side effects written up in the docs.

**thenavidm (`backends/navidm.py`)**

- **Catalog importer** (build time): for each repo, read `package.json` (`name`, `version`, `bin`, `license`, `engines`), the `desktop-extension/manifest.json` `user_config` (credential fields), the `SKILL.md` frontmatter, and the README exit-code table if present. This yields `settings` (env vars), `auth` and `license`. **Probe first** (L5-01): run `tools`, `schema`, `doctor --json` and `--help` on one installed connector to learn whether Slipway exposes `settings` as machine-readable output. If it does, the importer and runtime status use it and README scraping is dropped.
- **Install modes:**
  - `npx` (default, nothing installed globally; the version is pinned in the command).
  - `global`: `npm i -g @thenavidm/<x>-mcp-cli@<ver>`.
  - For unpublished pins, build from the exact source SHA in a temporary directory, using the checked-in lockfile, disabled lifecycle scripts and the TypeScript compiler. Install the resulting local tarball. Never silently substitute a different version.
  - Use the WhatsApp npm launcher under `npm/` for the Go binary and the Instagram Python project through uv. Derive capabilities from each declared executable and its help.
- **Run:** `<svc>-cli <tool> --agent`, with env injected from the profile. Exit codes map as 4 → `AuthRequired`, 10 → `Unconfigured`, 7 → `RateLimited`. Tagged-text output is passed through, and JSON is parsed only when present.
- **Serve:** `ServeSpec` is `npx -y -p @thenavidm/<x>@<ver> <svc>-mcp` (stdio), wrapped by `clitwy serve` so secrets come from the profile.
- **Auth:**
  - API-key services: clitwy prompts for the settings marked secret.
  - Loopback-OAuth services: clitwy runs the tool's `login` in a terminal or as a GUI job and records the token-file location. google-photos prints a refresh token, so clitwy captures it into the secret store when the user pastes it.
  - Multi-account JSON env vars (e.g. `BLUESKY_ACCOUNTS`) map to clitwy profiles where that is reasonable.
- **Licensing:** catalog metadata only. No thenavidm code goes into the wheel. The GUI shows an AGPL badge.
- **Safety:** agent exposures default to setting `<SVC>_READ_ONLY=1`. `<SVC>_CONFIRM` and `<SVC>_AUDIT_LOG` are profile options.

**CLI-Anything (`backends/clianything.py`)**

- **Catalog importer:** combine `registry.json` (harnesses), `public_registry.json` (third-party CLIs) and `matrix_registry.json` (workflows, catalogued as `bundle` providers that depend on other providers). The importer normalises the category vocabulary and flags the 11 registry entries with no in-repo harness.
- **Install:**
  - Harnesses: one `uv tool install "git+…@<pin>#subdirectory=<app>/agent-harness"` per harness, which gives isolation and avoids `cli-hub`'s shared pip. PyPI entries (zotero, inkstitch, tinyfish, meerk40t) install by package name.
  - Public entries: the package-manager allowlist (ADR-10).
- **Backing-app detection:** `runtimes/apps.py`, a curated map from app to binary name, path hints and version command, seeded from each harness's `find_<app>()`. Status shows whether the harness is installed, whether the app was found, and the app version.
- **Run:** `cli-anything-<app> --json …`. The REPL is reachable only through `clitwy run` in a TTY.
- **Skills:** use the SKILL.md inside the installed package (via `importlib.resources` in the tool's environment), falling back to the pinned canonical `skills/cli-anything-<app>/SKILL.md`. A `skill_md` field that holds a shell command (e.g. `npx skills add …`) is shown as a manual step, never executed automatically. The meta-skill is offered as an opt-in "one skill for all".
- **Platform:** honour `platform` and mark macOS-only (e.g. safari, iterm2) and Windows-only entries.

**mcp2cli extras (`backends/graphql.py`, catalog)**

- Add a `graphql` backend through the adapter, plus a curated catalog section that starts empty, with one tested example.
- Optionally expose mcp2cli session daemons as `clitwy run --session` for repeated agent calls.

**Runtimes (`runtimes/*`)**

- **Detection:** `node`, `npm` and `npx` versions and the global prefix; `uv`; Chrome-family browsers per OS; and app binaries.
- **Install hints per OS** (brew, winget or scoop, apt/dnf), printed but not run unless the user passes `--yes`. Silent installs of system software are out of scope.

### Phase 5: coding agents and skills (lanes L8, L9)

1. **Research:** confirm each agent's current config path, format, scope (user or project) and skills directory from official docs, and record the result with links in `src_docs/md/agents.md`. Per-agent expectations to verify (do not code from memory):
   - Claude Code: `~/.claude.json` and project `.mcp.json`, `claude mcp add`, `~/.claude/skills/`
   - Claude Desktop: `claude_desktop_config.json`
   - Codex: `~/.codex/config.toml` `[mcp_servers.*]`, plus its skills location
   - Cursor: `~/.cursor/mcp.json`
   - Gemini CLI: `~/.gemini/settings.json`
   - VS Code: `.vscode/mcp.json` and user settings
   - Windsurf: `~/.codeium/windsurf/mcp_config.json`
   - OpenCode: `opencode.json`
   - the cross-agent `~/.agents/skills` convention, if current
1. **`agents/base.py`:** `detect()`, `read_entries()`, `plan(desired) -> Diff`, `apply(diff, backup=True)` and `remove(owned_only=True)`. Use format-preserving editors (`tomlkit` for TOML; JSON with stable key order; JSONC where VS Code needs it).
1. **One adapter per agent,** with fixture-based tests (golden before and after files) and a real round trip on the developer machine under `-m agents`.
1. **`agents/shim.py` (`clitwy serve`):**
   - stdio servers: resolve the profile, then exec the backend's `ServeSpec`.
   - remote HTTP MCP: if the agent supports header env interpolation, write a native URL entry that references env vars. Otherwise, run a stdio↔HTTP bridge built on the `mcp` SDK. Spike first (L8-03).
1. **`agents/skills.py`:**
   - **Sources:** upstream SKILL.md for opencli, navidm and CLI-Anything, and generated for mcp2cli providers. Generation uses discovery output: the tool list with one line each, auth notes, `--list` and `--help` usage, and safety notes.
   - **Install mode:** link by default (a symlink, or a copy on Windows without symlink rights) into each agent's skills dir, under a `clitwy-` prefix.
   - **Updates:** sync on provider upgrade.
1. **Commands:**
   - `clitwy agent {ls,status,expose <provider> --to <agent>[,…] --as mcp|skill|both [--profile] [--scope user|project] [--dry-run],unexpose,sync,doctor}`
   - `clitwy skill {ls,show,install,rm,sync}`
1. **Self skill:** keep `skills/clitwy/SKILL.md`, update it for the 3.0 command tree, and offer `clitwy agent expose clitwy --as skill`.

### Phase 6: services and the Python API (lane L10, alongside phases 3–5)

- Each command in phases 3–5 is a thin Typer wrapper over `services/*`.
- `clitwy.api` re-exports `catalog()`, `search()`, `info()`, `install()`, `uninstall()`, `run()`, `auth_status()`, `profiles()`, `expose()` and `check()` with typed results.
- Docs show the same task three ways: CLI, Python and GUI.

### Phase 7: web GUI (lanes L11 backend, L12 frontend)

**Pages:**

1. **Dashboard:**
   - runtime prerequisites (Node, npm, uv, Chrome and the opencli extension)
   - installed counts per backend
   - providers needing attention (auth required, failed health, update available)
   - running jobs
1. **Catalog:**
   - faceted search over backend, kind (CLI or MCP), tags, auth type, license, platform and installed state
   - a provider card with description, pricing, requirements, license badge and an install button that starts a job
1. **Provider detail:**
   - versions, launchers and the commands or tools list (from discovery, cached)
   - profiles, auth status with login, logout and refresh buttons, and an env editor (masked)
   - exposures per agent, health check, logs, uninstall
1. **Profiles and secrets:** a global view of secrets (masked), env scopes and import/export of dotenv files.
1. **Agents:** detected agents with config paths, a matrix of exposures (provider × agent) with toggles, a diff preview before apply, backup and restore.
1. **Skills:** installed skills per agent, with source, sync state and a preview.
1. **Jobs:** a live log over SSE, history, and cancel.
1. **Settings:** state directory, bin directory, catalog refresh, keyring backend, migration status.

**Engineering rules:**

- The server is a thin layer over `services/*`, with no business logic in routes.
- Every mutating route has a CLI equivalent, shown as a "copy command" hint.
- The page stays usable without JavaScript where practical, through progressive enhancement.
- Performance targets: first paint under 300 ms locally; catalog search under 100 ms over about 720 providers (opencli catalogued per site, commands as sub-entries), using server-side filtering with an in-memory index.
- Accessibility: keyboard navigation, labelled controls, and contrast at WCAG AA.
- Cross-platform: the browser is opened with `webbrowser`, and `--no-browser` and `--port` are available. The server is tested on macOS, Windows and Linux in CI with headless smoke tests (Playwright, `-m gui`).
- Interactive auth (OAuth or an opencli login) runs as a job. The browser opens on the same machine, and the GUI shows the state while it waits.

### Phase 8: migration, docs, release 3.0

1. `clitwy migrate`, which can be run more than once and has a dry run:
   - detect the 2.x state (registry, baked.json, `credentials.json`, exports, console scripts)
   - regenerate shims for every installed or exported `mcx-*` name
   - import credentials into the default profiles
   - report legacy env var names
   - absorb `openapi/upgrade.py` and the legacy launcher reader
     The real upgrade path is the risk: `uv tool upgrade clitwy` removes the 2.x console scripts before `migrate` can run. The release is gated on an upgrade test in an isolated tool dir, and on first-run detection that offers migration (L13-02, L13-07).
1. Deprecation: `tw-*` and `mcxadmin-*` become hidden aliases that print a one-line notice, and are removed in 3.1.
1. Documentation (ProperDocs and MaterialX, `src_docs/md/`):
   - getting started (CLI and GUI)
   - one page per backend, covering prerequisites, install, auth and exposure
   - profiles, secrets and env vars
   - agents and skills
   - migration from 2.x
   - ADRs
   - Python API reference
1. `README.md` stays under 200 lines with a short hub overview. `CHANGELOG.md` and `DEPENDENCIES.md` gain new entries for `typer`, `rich`, `keyring`, `tomlkit`, `starlette`/`fastapi`, `uvicorn` and `jinja2`, plus the vendored htmx and alpine.
1. Release checks: wheel and sdist build; isolated-wheel acceptance on macOS (live) and a Windows/Linux CI smoke test; the wheel contains no vendor code; license audit of the vendored static assets.

______________________________________________________________________

## 6. Testing strategy

- **Unit:** models, catalog merge and validation, env precedence, secret stores (fake keyring), the diff planner for every agent adapter, envelope and exit-code mapping per backend.
- **Contract:**
  - mcp2cli adapter signatures and behaviour at 3.9.0.
  - Recorded JSON fixtures for `opencli list --catalog`, `opencli doctor`, `opencli auth status`, the thenavidm `tools`, `schema` and `doctor` output, and the CLI-Anything registries at the pin.
  - Refresh the connector captures with `uv run python scripts/importers/navidm.py vendor/thenavidm "$(mktemp -d)" --capture --output /tmp/navidm.json`. Compare the result with `src/clitwy/catalog/sources/navidm.json`. This builds pinned sources with Node and npm in temporary directories. Review changed settings before merging. Keep live account data out of fixtures.
- **Integration (markers):**
  - `node`: install an opencli public adapter and run it, e.g. `opencli hackernews top -f json`. Run one thenavidm connector with a no-auth `tools` call.
  - `chrome`: opencli with the extension.
  - `network`: live mcp2cli providers.
  - `agents`: real agent config round trips in a temporary HOME.
- **GUI:** route tests with the Starlette TestClient (token, CSRF, origin checks; job SSE), plus Playwright smoke tests for catalog search, install job, profile edit and the exposure toggle diff.
- **Acceptance:** an isolated-wheel install in a temporary `CLITWY_HOME`, running the README examples verbatim (`./test.sh`).
- **Coverage goal:** at least 80% on `core/`, `secrets/`, `services/` and `agents/`. Backends rely on contract plus integration tests.

______________________________________________________________________

## 7. Risks and mitigations

| Risk                                                           | Mitigation                                                                                                       |
| -------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| mcp2cli internals change                                       | ADR-5 adapter, contract tests, exact pin, upstream PRs for public hooks                                          |
| opencli churn (v2 changed its syntax and JSON)                 | pin the npm version; contract fixtures; a `doctor` that reports a version mismatch                               |
| Chrome extension can't be installed automatically              | guided step plus polling; document the CDP endpoint for headless use                                             |
| thenavidm: single maintainer, Slipway not visible, AGPL        | metadata only; npx pinned versions; probe-first design; AGPL badge; never vendored                               |
| CLI-Anything registry quality and shell `install_cmd`          | structured argv only; pinned SHA; allowlisted package managers; importer validation report                       |
| Competing config writers (Slipway `install`, cli-hub, plugins) | marker-tagged entries; touch only owned entries; `agent doctor` reports foreign entries for the same server      |
| Secrets leak into agent configs or logs                        | the launcher shim; redaction lists from profiles; tests that grep the written configs and logs for secret values |
| Keyring missing on headless Linux                              | file-store fallback with a one-time warning                                                                      |
| Scope creep into an "enterprise" app                           | §0 scope; no telemetry; one process; local only                                                                  |
| Breaking 2.x users                                             | ADR-9 state resolution; `clitwy migrate`; aliases kept for one minor release                                     |

______________________________________________________________________

## 8. Execution model with subagents

For issue 102, count independently verified TODO items against the full list, including verification tasks. The 95% target requires at least 130 of 136 items. Report remaining items explicitly. The hub must also work end to end across all named vendor families, profile and environment management, agent configuration, skills and browser administration. A high task count alone cannot establish that.

The pinned OpenCLI manifest contains 918 read and 308 write commands. Include both sibling plugins, Flow and GSC. Check all 37 root Node packages, the nested WhatsApp npm package and Instagram's Python project separately. Keep the 2.x launcher paths available until the migration checks pass.

- TODO.md is split into **lanes**. Each lane owns a disjoint set of files, so lanes can run as parallel subagents in separate worktrees once wave 0 has landed.
- **Waves:**
  - W0: L0 (serial)
  - W1: L1, L2, L3, L7
  - W2: L4, L5, L6, L8, L9 and L10
  - W3: L11, L12
  - W4: L13, L14
  - L15 (independent verification) reviews at the end of every wave.
- Each TODO item has an id, the files it owns, its dependencies and a `verify:` check. A subagent marks an item done only after its `verify:` passes. A separate verifier subagent confirms before the item moves to `CHANGELOG.md`.
- Integration happens per wave: rebase each lane onto main, run the full suite and graph change analysis, then integrate with an ordinary non-force push when the user asks for delivery.

______________________________________________________________________

## 9. Coverage matrix (goal → plan → TODO)

| Goal element                                  | Plan sections                                   | TODO ids                                                  |
| --------------------------------------------- | ----------------------------------------------- | --------------------------------------------------------- |
| Integrate opencli                             | §1.2, ADR-1, ADR-10, §5 phase 4 (opencli)       | L4-01…L4-10, L7-01…L7-03                                  |
| Integrate thenavidm                           | §1.2, ADR-1, ADR-3, ADR-10, phase 4 (thenavidm) | L5-01…L5-10                                               |
| Integrate CLI-Anything                        | §1.2, ADR-1, ADR-10, phase 4 (CLI-Anything)     | L6-01…L6-10, L7-04                                        |
| Keep and extend mcp2cli support               | ADR-5, phase 2, phase 4 (mcp2cli extras)        | L2-01…L2-10                                               |
| Installing                                    | ADR-1, ADR-7, §4.2 `install`, phases 2 and 4    | L1-04, L2-04…L2-06, L4-03, L5-04, L6-04, L7-\*            |
| Managing (status, upgrade, uninstall, health) | §4.2, phase 2 (health), phase 7 dashboard       | L10-03, L10-06, L2-07, L2-08, L4-05, L5-08, L6-05, L11-\* |
| Authenticating                                | ADR-3, phase 3, backend auth per lane           | L3-04…L3-06, L4-06, L5-06, L6-07                          |
| Stored OAuth profiles                         | ADR-3, phase 3 items 2 and 4                    | L3-03, L3-05, L3-06                                       |
| Configuring env vars                          | ADR-3, phase 3 item 3                           | L3-07, L3-08, L10-09                                      |
| Configuring coding agents                     | ADR-6, phase 5                                  | L8-01…L8-12                                               |
| Agent skills for CLIs and MCPs                | ADR-6, phase 5 item 5                           | L9-01…L9-08                                               |
| Larger refactor and rewrite                   | §3, ADR-4, ADR-5, ADR-7, ADR-9, phases 1, 2, 6  | L0-*, L1-*, L2-*, L10-*                                   |
| Cross-platform web GUI                        | ADR-8, phase 7                                  | L11-01…L11-10, L12-01…L12-10                              |
| Migration of 2.x users                        | ADR-9, phase 8                                  | L13-01…L13-07, L0-09 (golden baselines)                   |
| Docs, tests, release                          | §6, phase 8                                     | L14-*, L15-*                                              |

______________________________________________________________________

## 10. Later (not scheduled)

- `clitwy mcp serve-all`: one aggregated MCP server that exposes installed CLI providers as tools for agents with few MCP slots.
- A keyring-backed mcp2cli `TokenStorage` by default (after the phase 3 spike).
- A desktop window through `pywebview` around the same GUI, if the user asks.
- Upstream PRs: mcp2cli public hooks; a machine-readable settings export for Slipway; CLI-Anything registry fields `detect_cmd` and `platform` for every entry.
