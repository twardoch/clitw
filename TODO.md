---
this_file: TODO.md
---

# TODO: clitwy 3 hub (mirrors PLAN.md)

How to use this file:

- Each `## Lane` is assigned to one subagent. A lane owns the listed paths, and other lanes don't edit them.
- Run waves in order: **W0** L0 → **W1** L1, L2, L3, L7 → **W2** L4, L5, L6, L8, L9, L10 → **W3** L11, L12 → **W4** L13, L14. L15 verifies at the end of each wave.
- Item format: `- [ ] ID: task (files) · depends: … · verify: …`
- An item is ticked only after its `verify:` passes and the L15 verifier agrees. Then move the evidence to `CHANGELOG.md`.
- Shared files: `pyproject.toml` sections are owned as follows: L0 `[tool.pytest]`; the lane whose item first needs a runtime dependency adds it to `[project.dependencies]` or an extra; L10 `[project.scripts]` and `hatch_build.py`; L14 everything else. `src_docs/md/adr/` belongs to L0. Other lanes may only append numbered amendment files (`NNN-amend-*.md`).
- Default test command: `uv run pytest -q`. Marked suites: `-m node`, `-m chrome`, `-m network`, `-m agents`, `-m gui`.

## Lane L0: baseline and contracts (W0, serial, one agent)

Owns: `AGENTS.md`, `src_docs/md/adr/`, `src/clitwy/core/models.py`, `core/errors.py`, `backends/base.py`, `secrets/store.py` (protocol), `core/jobs.py` (protocol), `src/clitwy/catalog/pins.toml`, `pyproject.toml` `[tool.pytest]`, `tests/golden/2x/`.

- [x] L0-01: Verify and land the in-flight `clitwy check` work (health\*.py, catalogs, tests, docs) and record the test baseline in WORK.md (working tree as is) · depends: none · verify: `uv run pytest -q` all pass; count recorded
- [x] L0-02: Rewrite the stale AGENTS.md: real layout, test commands, vendor policy (git-ignored; opencli/thenavidm are symlinks into fontlab-zooco; never read at runtime) · depends: none · verify: no "specification stage" text; commands in it run
- [x] L0-03: Write ADR-1…ADR-10 from PLAN §2 into `src_docs/md/adr/` and add them to mkdocs nav · depends: none · verify: `properdocs build --strict` passes
- [x] L0-04: Add pytest markers `network,node,chrome,agents,gui,slow`; the default run deselects them · depends: none · verify: `uv run pytest -q` runs offline; `--markers` lists them
- [x] L0-05: Create `catalog/pins.toml` with the opencli repo SHA, CLI-Anything `34f5195`, mcp2cli `3.9.0` and each thenavidm repo HEAD and npm version · depends: none · verify: a test parses pins.toml; every key is non-empty
- [x] L0-06: Add `pydantic` to dependencies and write the `core/models.py` Pydantic models `Provider`, `AuthMethod`, `Setting`, `Requirement`, `SkillSource`, `Profile`, `SecretRef`, `Exposure`, `InstallState`, `AuthState`, `RunResult`, `ServeSpec`, `Job`/`JobEvent`, with the per-backend install specs as a discriminated union (PLAN §4) · depends: none · verify: unit tests for valid and invalid records per backend
- [x] L0-07: Define `backends/base.py` (the `Backend` Protocol and a backend registry), `secrets/store.py` (the `SecretStore` Protocol) and `core/jobs.py` (the Job API) · depends: L0-06 · verify: mypy or pyright clean; a fake backend passes a protocol conformance test
- [x] L0-09: Capture 2.x golden baselines from the current tree before any refactor: `--help` output of every command and subcommand, `info`/`search`/`catalog --json` and `--md` output for sample providers, Python API results (`catalog()`, `integration()`), the launcher list, and the wheel console-script list → `tests/golden/2x/` · depends: L0-01 · verify: golden test passes on the current tree and fails if one byte of fixture output changes
- [x] L0-08: Define `core/errors.py` typed errors (`AuthRequired`, `Unconfigured`, `RateLimited`, `BridgeUnavailable`, `PrereqMissing`, `NotInstalled`, `WriteBlocked`, …) mapped to CLI exit codes and HTTP statuses · depends: none · verify: mapping table test

## Lane L1: core infrastructure (W1)

Owns: `core/catalog.py`, `core/registry.py`, `core/paths.py`, `core/fsutil.py`, `core/procs.py`, `core/jobs.py` (implementation), `src/clitwy/catalog/*.json|yaml`, `services/catalog_service.py`.

- [x] L1-01: `core/fsutil.py`: atomic write, timestamped backup and owner-only permission helpers; replace the 3 `atomic()` copies · depends: L0-07 · verify: grep finds no other atomic implementations; tests pass
- [x] L1-02: `core/paths.py`: ADR-9 resolution (`CLITWY_HOME` > `CLITW_HOME` > existing `~/.local/share/clitw` > new `clitwy`), bin dir and per-profile dirs · depends: L0-06 · verify: tests for each resolution branch on POSIX and Windows paths
- [x] L1-03: `core/catalog.py` plus the converter that turns `mcp/catalog.json`, `openapi/catalog.json`, `services.yaml` and `health_catalog.json` into `catalog/providers.json`, `sources/{mcp,openapi}.json`, `pricing.yaml` and `health.json`; load-time validation and user overlay (generalising envinfo.yaml) · depends: L0-06 · verify: round-trip test shows all 140 MCP and 258 OpenAPI entries with identical auth, url, probe and pricing; invalid overlay fails loudly; additive: old `mcp/catalog.json` and `openapi/catalog.json` are still generated (from providers.json) until L10-04 removes their readers in `hatch_build.py` and `[tool.uv] cache-keys`; `uv build` succeeds
- [x] L1-04: `core/registry.py`: a single access point for baked.json (mcp2cli-compatible), openapi.json, exports and uninstalled, with a filelock; replace the 8+ direct readers · depends: L1-01, L1-02 · verify: grep shows `baked.json` opened only in registry.py; existing install tests pass
- [x] L1-05: `core/procs.py`: a subprocess runner with deadline, scoped env and redaction, JSON envelope parsing (opencli `{ok,data,error}`, slipway stderr JSON) and exit-code→error mapping · depends: L0-08 · verify: tests against fake scripts for each envelope and exit code
- [x] L1-06: `core/jobs.py` implementation: in-memory registry, event streaming (sync iterator and async generator), cancellation, log persistence to `state/jobs/` · depends: L0-07 · verify: tests for concurrent jobs, cancel and replay of the log
- [x] L1-07: `services/catalog_service.py`: search, info and facets (backend, kind, tags, auth, license, platform, installed) over about 720 providers (opencli catalogued per site) · depends: L1-03, L0-09 · verify: search finishes in under 100 ms on the full catalog (about 720 providers; timed test); `info`/`search` outputs match the L0-09 goldens

## Lane L2: mcp2cli backends refactor (W1)

Owns: `backends/mcp2cli_adapter.py`, `backends/mcp.py`, `backends/openapi.py`, `backends/graphql.py`, `backends/local.py`, `quirks/`, `health/`, old `src/clitwy/mcp/*` and `src/clitwy/openapi/*` (removed once ported).

- [x] L2-01: Move every mcp2cli private symbol and monkeypatch (`_main_impl`, `_split_at_subcommand`, `_build_main_parser`, `_exc_leaves`, `_json_pointer_*`, `build_oauth_provider`, `resolve_refs`, `streamable_http_client`) into `mcp2cli_adapter.py` · depends: L0-07 · verify: grep finds `mcp2cli.` only in the adapter; all tests pass
- [x] L2-02: Contract tests for each adapter-used mcp2cli symbol (signature, behaviour) at 3.9.0 · depends: L2-01 · verify: tests fail when run against a deliberately mismatched stub
- [x] L2-03: Move the Higgsfield, DocuSign and LMNT special cases into `quirks/`, registered by provider id · depends: L2-01 · verify: grep finds no provider names in core or backends; affected provider tests pass
- [x] L2-04: `backends/mcp.py` implementing `Backend` (install, status, auth, run, serve_command, skill = generated) by porting `mcp/install.py`, `runtime.py`, `login.py`, `oauth.py`, `probe.py` and `config.py`, with shared install/try helpers · depends: L1-04, L2-01 · verify: existing MCP tests pass through the new backend; isolated-wheel `mcp try` on an anonymous provider
- [x] L2-05: `backends/openapi.py`, ported from `openapi/*`, including Swagger 2 conversion and spec snapshots · depends: L1-04, L2-01 · verify: existing OpenAPI tests pass; `mcx-crates-io-apik get-site-metadata` works from an isolated wheel
- [x] L2-06: `backends/local.py`, generalising `mcp install --stdio` to any local stdio MCP executable or plain CLI · depends: L2-04 · verify: the DaVinci-Resolve-style fixture executable lists its tools
- [x] L2-07: Split `health/` (from health.py and health_probes.py) to read recipes from `catalog/health.json`; `health_legacy.py` stays where it is and is imported unchanged (L13-04 moves it later) · depends: L1-03 · verify: test_health passes unchanged
- [x] L2-08: The `upgrade` operation for mcp and openapi providers (re-snapshot the spec, re-pin) · depends: L2-04, L2-05 · verify: test upgrades a fixture spec and keeps the old snapshot
- [x] L2-09: `backends/graphql.py` through the adapter, plus one curated, tested public GraphQL entry · depends: L2-01 · verify: `-m network` test lists GraphQL commands
- [x] L2-10: Upstream issues or PR drafts for mcp2cli public hooks (OAuth provider factory, ref resolver, runtime-configurable dirs), saved in `issues/` · depends: L2-02 · verify: drafts exist and cite the adapter lines

## Lane L3: secrets, profiles, env, OAuth (W1)

Owns: `secrets/*`, `services/profile_service.py`, `services/auth_service.py`. (The CLI wiring for these is L10-09 in W2.)

- [x] L3-01: `FileStore`, ported from `credentials.py` (0600, owner check, symlink refusal) · depends: L0-07 · verify: existing test_credentials passes against FileStore
- [x] L3-02: Add the `keyring` dependency; `KeyringStore` using `keyring`, with automatic fallback and a one-time warning when no backend exists · depends: L3-01 · verify: tests with a fake keyring backend and with the null backend (fallback path)
- [x] L3-03: `secrets/profiles.py`: profile CRUD, default profile per provider, `resolve_env()` with ADR-3 precedence and a redaction list · depends: L3-01 · verify: precedence matrix tests (env > --env-file > profile > global > catalog default)
- [x] L3-04: `services/auth_service.py`: login, logout, status and refresh dispatched to each backend; `auth --list` and `--skip-through` kept · depends: L3-03, L2-04 · verify: test_cli auth cases pass; status JSON schema test
- [x] L3-05: `secrets/oauth.py`: per-profile mcp2cli token dirs, a status reader and logout (moved from `mcp/oauth.py`, refresh and scope preservation kept) · depends: L3-03, L2-01 · verify: two profiles for one provider keep separate token dirs; refresh test passes
- [x] L3-06: Spike: keyring-backed mcp2cli `TokenStorage` through the adapter behind `CLITWY_OAUTH_KEYRING=1` · depends: L3-05 · verify: a written report in WORK.md, plus a test proving tokens never touch disk when the flag is on
- [x] L3-07: `secrets/envfiles.py`: dotenv import and export, masked show; global and per-profile env · depends: L3-03 · verify: import → export round trip with values masked on screen
- [x] L3-08: Service functions for `secret`, `profile` and `env` operations, with typed results ready for the CLI and GUI (`services/profile_service.py`) · depends: L3-03, L3-07 · verify: service unit tests; `--json` result schemas defined

## Lane L7: runtimes and prerequisites (W1)

Owns: `runtimes/*`.

- [x] L7-01: `runtimes/node.py`: detect node, npm and npx versions and the global prefix; compare with requirements (≥20.18.1 for opencli, ≥22 for navidm) · depends: L0-06 · verify: tests with fake PATH binaries for missing, old and ok versions
- [x] L7-02: `runtimes/chrome.py`: Chrome, Edge, Brave and Arc discovery per OS · depends: none · verify: unit tests on fake paths per OS; live check on macOS
- [x] L7-03: OS install hints (brew, winget or scoop, apt or dnf) printed by default and run only with `--yes` · depends: L7-01 · verify: hint snapshot tests per OS
- [x] L7-04: `runtimes/apps.py`: app → binary, path hints and version command map for CLI-Anything backing apps, seeded from each harness's `find_<app>()` at the pin · depends: L0-05 · verify: the map covers every in-repo harness; detection tests with fake binaries
- [x] L7-05: `runtimes/uv.py`: detect uv and wrap `uv tool install|upgrade|uninstall|list --json` · depends: L1-05 · verify: tests with a fake uv; a real `-m slow` install of a tiny package

## Lane L4: opencli backend (W2)

Owns: `backends/opencli*`, `scripts/importers/opencli.py`, `catalog/sources/opencli.json`, `tests/fixtures/opencli/`.

- [x] L4-01: Record contract fixtures at the pin: `opencli --version`, `list --catalog -f json`, `doctor -f json`, `auth status -f json`, `<site> <cmd> --help -f json`, success and error envelopes · depends: L0-05 · verify: fixtures committed, no personal data (grep review)
- [x] L4-02: Importer from `cli-manifest.json` → `sources/opencli.json`: one provider per site with sub-commands (access, strategy, args, columns), license Apache-2.0 and provenance · depends: L1-03, L4-01 · verify: 171 sites and 1,226 commands imported; validation passes
- [x] L4-03: install and upgrade: `npm i -g @jackwener/opencli@<pin>` with Node prerequisite checks; uninstall · depends: L7-01, L4-01 · verify: `-m node` real install in a temporary npm prefix; `opencli --version` matches the pin
- [x] L4-04: Guided extension setup: open the Web Store page, poll `doctor` until `extensionConnected`, offer `OPENCLI_CDP_ENDPOINT` as the alternative · depends: L4-03, L7-02 · verify: fixture-driven state-machine test; manual `-m chrome` check logged in WORK.md
- [x] L4-05: status: version, daemon state, extension, port 19825 ownership, adapter shadows · depends: L4-01 · verify: fixture tests for each doctor issue type
- [x] L4-06: auth: `auth status -f json` per site; login runs `opencli <site> login` with the clitwy profile mapped to `--profile`; exit code 77 → AuthRequired, 69 → BridgeUnavailable · depends: L3-03, L4-01 · verify: exit-code mapping tests; profile mapping test
- [x] L4-07: run: `clitwy run opencli:<site> <cmd>` parses the envelope; `access: write` requires `--allow-write` or a profile permission · depends: L1-05, L4-02 · verify: tests show write blocked and allowed; `-m node` live `opencli hackernews top -f json`
- [x] L4-08: plugins: `clitwy opencli plugin install|ls|rm|update` passes through; status from `plugins.lock.json` · depends: L4-03 · verify: fixture test; `-m node` install of both `opencli-plugin-gsc` and `opencli-plugin-flow` from local paths
- [x] L4-09: Runtime catalog refresh from `list --catalog` or paginated `list` on unknown-option errors that merges user and plugin adapters into status (not into the shipped catalog) · depends: L4-02, L4-05 · verify: user adapter fixture appears with origin "user"
- [x] L4-10: skills: upstream skills via `opencli skills read -f json`, plus a generated per-site skill (commands, access, login notes) · depends: L9-01 · verify: skill renders; frontmatter validates
- [x] L4-11: Offline Vexy inventory: `scripts/importers/vexy.py` → `catalog/plugins/vexy.json` at the pinned revision, `clitwy opencli vexy [SITE]`, `api.vexy_commands` and per-command time limits in `run_plugin` · depends: L4-08 · verify: 85 sites and 228 commands, exactly three writes; timeout table tests; listing never starts OpenCLI
- [ ] L4-12: Check `vexy-mellow invoices`, `tasks` and `invoice-pdf` against a signed-in Mellow client account and correct the inventory if commands change · depends: L4-11 · verify: help and one read in a named profile recorded in WORK.md without account data

## Lane L5: thenavidm backend (W2)

Owns: `backends/navidm*`, `scripts/importers/navidm.py`, `catalog/sources/navidm.json`, `tests/fixtures/navidm/`.

- [x] L5-01: Probe first: install one MIT connector (e.g. bluesky) in a temporary prefix and record `--help`, `tools --json`, `schema <cmd>`, `doctor --json` and `login --help`, plus `agent-context`. Decide whether Slipway exposes `settings` in machine-readable form and record the decision in WORK.md · depends: L7-01 · verify: fixtures committed; decision documented
- [x] L5-02: Importer for 39 repos: package.json (name, version, bin, license, engines), desktop-extension `user_config`, SKILL.md frontmatter, README exit-code table (or the L5-01 machine output) → `sources/navidm.json` with settings, auth, license and requires · depends: L5-01, L1-03 · verify: 37 root npm packages, WhatsApp npm/ and Instagram pyproject.toml imported with exact licenses including 19 AGPL entries
- [x] L5-03: Prerequisite Node ≥22 and a pinned npm version per provider · depends: L7-01 · verify: status reports PrereqMissing on Node 20 (fake)
- [x] L5-04: install modes `npx` (default, nothing global) and `global` (`npm i -g @thenavidm/<x>@<ver>`); uninstall · depends: L5-03 · verify: `-m node` global install and uninstall in a temporary prefix, including WhatsApp. Test source builds for unpublished Bluesky, Facebook, TikTok and YouTube pins. Verify Instagram install and removal with isolated uv tools
- [x] L5-05: run: `<svc>-cli <tool> --agent` when installed globally, otherwise `npx -y -p @thenavidm/<x>@<ver> <svc>-cli <tool> --agent`, with env from the profile; exit codes 4 → AuthRequired, 10 → Unconfigured, 7 → RateLimited; tagged text passed through · depends: L1-05, L3-03 · verify: fake-binary tests per exit code; `-m node` live `tools` call
- [x] L5-06: auth: API-key settings prompted into the secret store; loopback OAuth runs the tool's `login` as a job and records the token-file location; the google-photos refresh token is captured when pasted; multi-account JSON env mapped to profiles · depends: L3-03, L3-04 · verify: tests for each auth style with fake binaries
- [x] L5-07: serve: a `ServeSpec` for `npx -y -p @thenavidm/<x>@<ver> <svc>-mcp`, defaulting `<SVC>_READ_ONLY=1` for agent exposures · depends: L5-04 · verify: ServeSpec snapshot; READ_ONLY is present unless overridden
- [x] L5-08: status: `doctor --json` (network off by default) and installed version vs the pin · depends: L5-01 · verify: fixture tests
- [x] L5-09: skills: the upstream root `SKILL.md`, rewritten so its install instructions point at clitwy commands rather than Slipway `install` · depends: L9-01 · verify: rendered skill contains no `install claude-code` instruction
- [x] L5-10: Guard: detect Slipway-written agent entries for the same server and report them in `agent doctor` (never delete foreign entries) · depends: L8-02 · verify: fixture config with a foreign entry is reported and left untouched

## Lane L6: CLI-Anything backend (W2)

Owns: `backends/clianything*`, `scripts/importers/clianything.py`, `catalog/sources/clianything.json`, `tests/fixtures/clianything/`.

- [x] L6-01: Importer: registry.json (79), public_registry.json (24), matrix_registry.json (5) at the pin → normalised categories; flags the entries with no in-repo harness; license per entry (Apache-2.0 vs MIT conflict noted) · depends: L1-03, L0-05 · verify: counts match; validation report lists the 11 dangling entries
- [x] L6-02: Model matrices as `bundle` providers that depend on member providers · depends: L6-01 · verify: installing a bundle plans installs of its members (dry run test)
- [x] L6-03: Structured install argv only, with no shell: harness → `uv tool install "git+https://github.com/HKUDS/CLI-Anything.git@<sha>#subdirectory=<app>/agent-harness"`; PyPI harnesses by name; public entries through the allowlist (npm, uv, pipx, brew, cargo) with name regex validation · depends: L7-05 · verify: tests reject a malicious install_cmd; argv snapshots
- [x] L6-04: install, upgrade and uninstall through `runtimes/uv.py` and the allowlisted managers · depends: L6-03 · verify: `-m slow` real install of one light harness (e.g. a pure-Python fallback such as gimp/Pillow); `cli-anything-<app> --json --help` works
- [x] L6-05: Backing-app status through `runtimes/apps.py` (installed, path, version); platform gating (macOS-only, Windows-only) · depends: L7-04 · verify: status fixtures; a Windows-only entry is hidden or blocked on macOS
- [x] L6-06: run: `cli-anything-<app> --json …`; the REPL only in a TTY through `clitwy run` · depends: L1-05 · verify: JSON output and error-JSON tests with a fake harness
- [x] L6-07: auth for the few web-service harnesses (keys through settings) · depends: L3-03 · verify: env injection test
- [x] L6-08: skills: the installed package's SKILL.md through the tool env (`importlib.resources`), falling back to the pinned canonical copy; shell-command `skill_md` shown as a manual step and never executed; meta-skill opt-in · depends: L9-01 · verify: tests for each source type; no subprocess is spawned for a command-type skill_md
- [x] L6-09: Never call `cli-hub`; if a later need appears, set `CLI_HUB_NO_ANALYTICS=1` (a guard test) · depends: none · verify: grep test finds no `cli-hub` invocation without the env var
- [x] L6-10: A drift report: the canonical vs packaged SKILL.md differences at the pin, written to `issues/` as an upstream note · depends: L6-01 · verify: report lists the gimp discrepancy

## Lane L8: coding-agent configuration (W2)

Owns: `agents/base.py`, `agents/<client>.py`, `agents/shim.py`, `services/agent_service.py`, `cli/commands/agent.py`, `src_docs/md/agents.md`.

- [x] L8-01: Research from official docs (Context7 or vendor docs) the current MCP config path, format, scope and skills dir for Claude Code, Claude Desktop, Codex CLI, Cursor, Gemini CLI, VS Code, Windsurf and OpenCode, plus the `~/.agents/skills` convention; record links and dates in `agents.md` · depends: none · verify: every agent row has a cited source and a date
- [x] L8-02: Add the `tomlkit` dependency; `agents/base.py`: `detect`, `read_entries`, `plan → Diff`, `apply(backup)` and `remove(owned_only)`; marker tagging; format-preserving editors (tomlkit, stable JSON, JSONC) · depends: L0-06, L1-01 · verify: idempotence test (apply twice gives no diff); foreign entries are never touched
- [x] L8-03: Spike: header env interpolation per agent vs a stdio↔HTTP bridge built on the `mcp` SDK for remote MCP providers; decide per agent · depends: L8-01 · verify: decision table in agents.md; bridge prototype lists the tools of one remote provider
- [x] L8-04: `agents/shim.py`: `clitwy serve <provider> [--profile]` resolves secrets and execs the ServeSpec (stdio) or runs the bridge · depends: L8-03, L3-03 · verify: an MCP client test lists tools through the shim; written configs contain no secret values (grep test)
- [x] L8-05: Claude Code adapter (user and project scope) · depends: L8-02 · verify: golden before and after fixtures; `-m agents` round trip in a temporary HOME
- [x] L8-06: Codex adapter (TOML) · depends: L8-02 · verify: golden fixtures; tomlkit keeps comments
- [x] L8-07: Cursor and Windsurf adapters · depends: L8-02 · verify: golden fixtures
- [x] L8-08: Gemini CLI and OpenCode adapters · depends: L8-02 · verify: golden fixtures
- [x] L8-09: VS Code (JSONC, workspace and user) and Claude Desktop adapters · depends: L8-02 · verify: golden fixtures; JSONC comments kept
- [x] L8-10: `services/agent_service.py`: expose, unexpose, sync and status over a provider × agent matrix, with exposure modes mcp, skill, both and none · depends: L8-04…L8-09, L9-02 · verify: matrix tests; `--dry-run` prints a unified diff
- [x] L8-11: CLI `clitwy agent ls|status|expose|unexpose|sync|doctor` · depends: L8-10, L10-01 · verify: CliRunner tests; doctor reports foreign and duplicate entries
- [x] L8-12: Backup and restore: `clitwy agent restore <agent> [--at TIMESTAMP]` · depends: L8-02 · verify: apply → restore gives a byte-identical original

## Lane L9: skills (W2)

Owns: `agents/skills.py`, `skills/clitwy/SKILL.md`, `cli/commands/skill.py`.

- [x] L9-01: `SkillDoc` sources: an upstream file, a path inside an installed package, generated, and a manual command; frontmatter validation · depends: L0-06 · verify: unit tests per source type
- [x] L9-02: Install by symlink (copy on Windows without symlink rights) into each agent's skills dir under a `clitwy-` prefix; remove owned skills only · depends: L9-01, L8-01 · verify: temporary-HOME tests on POSIX; Windows copy-path test
- [x] L9-03: Generator for mcp2cli providers: tool list, auth notes, `--list`/`--help` usage, safety notes · depends: L2-04 · verify: snapshot of a generated skill for a fixture MCP server
- [x] L9-04: Sync skills on provider upgrade and report stale ones · depends: L9-02 · verify: upgrade fixture flags a stale skill
- [x] L9-05: CLI `clitwy skill ls|show|install|rm|sync` · depends: L9-02, L10-01 · verify: CliRunner tests
- [x] L9-06: Update `skills/clitwy/SKILL.md` for the 3.0 command tree (catalog, install, auth, profile, agent, gui) · depends: L10-05 · verify: every command in the skill exists in `clitwy --help` output (test)
- [x] L9-07: Opt-in meta-skills (CLI-Anything meta-skill, opencli-usage) offered as "one skill for all" · depends: L9-02 · verify: install and remove test
- [x] L9-08: Self-exposure: `clitwy agent expose clitwy --as skill` · depends: L9-06, L8-10 · verify: skill appears in a temporary Claude Code skills dir

## Lane L10: CLI rewrite, services and Python API (W2)

Owns: `cli/app.py`, `cli/render.py`, `cli/commands/{catalog,search,info,install,uninstall,upgrade,run,status,check,doctor,groups,gui,mcp,openapi,auth,secret,profile,env}.py`, `services/{install,run,health}_service.py`, `api.py`, `hatch_build.py`, `pyproject.toml` scripts.

- [x] L10-01: Validate Typer vs Click vs cyclopts against our needs (passthrough argv for `run`, help quality, completion, CliRunner) and record the choice in an ADR amendment; add the chosen framework plus `rich` to dependencies; build the root app with global `--json/--md/--home/--profile/--verbose` · depends: L0-03 · verify: ADR updated; `clitwy --help` renders
- [x] L10-02: Port the existing commands (catalog, search, info, openapi/mcp install|try|login, auth, check, uninstall, run, groups, doctor) with flag compatibility · depends: L10-01, L2-04, L2-05, L0-09 · verify: the L0-09 golden help and output tests pass (allowing for intended help-text differences)
- [x] L10-03: Unified `clitwy install|uninstall|upgrade <provider-id or legacy name>` across backends, as jobs with Rich progress · depends: L10-02, L1-06 · verify: install of an mcp, an openapi and (fake) opencli, navidm and clianything providers works through one command
- [x] L10-04: Single launcher mechanism: shims in the bin dir execute `clitwy run <name>`; remove the about 380 wheel console scripts; keep `clitwy` plus the `mcx` alias · depends: L10-03, L1-04 · verify: the wheel has 2 console scripts; an installed `mcx-crates-io-apik` shim works from an isolated wheel
- [x] L10-05: `services/run_service.py` plus `api.run(capture=True) -> RunResult` (stdout, stderr, code, parsed JSON); `catalog()`, `integration()` and the plain `run()` signatures unchanged · depends: L10-03 · verify: Python API tests, old and new
- [x] L10-06: Unified `clitwy status [provider]` and `clitwy check` across all backends (auth, health, update available) · depends: L2-07, L4-05, L5-08, L6-05 · verify: mixed-backend fixture status JSON schema test
- [x] L10-07: `clitwy doctor` extended with runtime prerequisites (L7) and per-backend doctors · depends: L7-01, L7-02, L4-05 · verify: doctor JSON lists node, uv, chrome, the opencli bridge and the agents detected
- [x] L10-09: CLI `clitwy secret|profile|env|auth …` and the `--profile` global flag over the L3 services · depends: L10-01, L3-04, L3-08 · verify: CliRunner tests per subcommand; `auth --list`/`--skip-through` goldens pass
- [x] L10-08: Shell completion install (`clitwy --install-completion`) documented · depends: L10-01 · verify: completion script generated for bash, zsh, fish and PowerShell

## Lane L11: web GUI backend (W3)

Owns: `gui/server.py`, `gui/routes/*`, `gui/security.py`, `tests/gui/` (except `tests/gui/e2e/`).

- [x] L11-01: Stack decision spike: Starlette or FastAPI with htmx and Alpine (recommended) vs NiceGUI vs a release-built SPA. Criteria: no Node build, cold start under 1 s, wheel size, SSE support, Windows behaviour. Record an ADR amendment · depends: L0-03 · verify: ADR records measured start time and wheel delta
- [x] L11-02: Add the `gui` extra (stack chosen in L11-01); app factory, `clitwy gui [--port] [--no-browser]`, 127.0.0.1 bind, random per-launch token (URL → HttpOnly cookie), Origin/Host checks, CSRF on POST · depends: L11-01 · verify: TestClient tests reject a missing token, foreign origin and missing CSRF
- [x] L11-03: Job routes with SSE log streaming, cancel and history; survives page reloads · depends: L1-06, L11-02 · verify: SSE test receives ordered events; cancel stops a fake job
- [x] L11-04: Catalog and search routes (facets, paging) over `catalog_service` · depends: L1-07 · verify: response time under 100 ms in test; facet counts correct
- [x] L11-05: Provider routes: detail, install, upgrade and uninstall (jobs), discovery cache · depends: L10-03 · verify: route tests with fake backends
- [x] L11-06: Profiles, secrets and env routes; values masked, reveal needs re-confirmation; dotenv import and export · depends: L3-03, L3-07 · verify: no secret value appears in any HTML response unless revealed (test)
- [x] L11-07: Auth routes: login, logout, refresh and status per provider/profile, with interactive flows as jobs · depends: L3-04 · verify: fake OAuth job flow test
- [x] L11-08: Agent and skill routes: detected agents, exposure matrix, diff preview, apply, restore · depends: L8-10, L9-05 · verify: diff preview equals the CLI `--dry-run` output
- [x] L11-09: Dashboard and settings routes: prerequisites, counts, attention list, state paths, catalog refresh, migration status · depends: L10-06, L10-07 · verify: route snapshot tests
- [ ] L11-10: Each mutating route returns its equivalent CLI command string for the "copy command" hint · depends: L11-05…L11-08 · verify: a test runs the returned command through CliRunner and gets the same effect

## Lane L12: web GUI frontend (W3)

Owns: `gui/templates/*`, `gui/static/*`, `tests/gui/e2e/`.

- [x] L12-01: Vendor htmx and Alpine (pinned versions, license files) and a small CSS system with light and dark themes; no Node build · depends: L11-01 · verify: assets load offline; licenses present in the wheel
- [x] L12-02: Base layout, navigation, toasts and the job drawer (live SSE log) · depends: L11-03 · verify: Playwright shows a job log streaming
- [x] L12-03: Dashboard page · depends: L11-09 · verify: Playwright smoke test
- [x] L12-04: Catalog page: faceted search, provider cards, license, platform and requirement badges, install button · depends: L11-04 · verify: typing filters results in under 150 ms end to end
- [x] L12-05: Provider detail page: commands or tools, profiles, auth buttons, masked env editor, exposures, health, logs · depends: L11-05…L11-07 · verify: Playwright edit-env flow keeps the value masked
- [x] L12-06: Profiles and secrets page, including dotenv import and export · depends: L11-06 · verify: Playwright flow
- [x] L12-07: Agents page: exposure matrix with toggles, diff modal, apply, restore · depends: L11-08 · verify: Playwright toggle shows the diff and applies it
- [x] L12-08: Skills page and jobs history page · depends: L11-08, L11-03 · verify: Playwright smoke test
- [x] L12-09: Accessibility pass: keyboard navigation, labels, focus order, WCAG AA contrast · depends: L12-03…L12-08 · verify: axe-core (Playwright) shows no serious violations
- [ ] L12-10: Cross-platform CI smoke test (macOS, Windows, Linux): start the GUI headless, load the dashboard, run one fake install job · depends: L12-02 · verify: CI matrix green

## Lane L13: migration from 2.x (W4)

Owns: `migrate/*`, `services/migrate_service.py`, `cli/commands/migrate.py`.

- [x] L13-01: Detect 2.x state: registry, baked.json, credentials.json, exports ledger, legacy console scripts and launchers on PATH · depends: L1-04 · verify: fixture of a 2.0.1 home is detected completely
- [x] L13-02: Regenerate shims for every installed or exported `mcx-*` name; re-runnable; `--dry-run` · depends: L10-04, L13-01 · verify: after migration every old name runs; a second run reports no changes; real upgrade path: in an isolated `UV_TOOL_DIR` and bin dir, `uv tool install clitwy==2.0.1`, install a provider, `uv tool upgrade` to the 3.0 wheel, then `mcx-crates-io-apik --help` works
- [x] L13-03: Non-destructive import of credentials.json into default profiles in the secret store; keep the file until confirmed · depends: L3-02, L13-01 · verify: keys resolve identically before and after; file untouched without `--confirm`
- [x] L13-04: Absorb `openapi/upgrade.py` and `health_legacy.py` into `migrate/` · depends: L2-07 · verify: their tests pass from the new location
- [x] L13-05: Deprecation: `tw-*`/`mcxadmin-*` and `CLITW_*` env vars become hidden aliases with one-line notices; removal scheduled for 3.1 · depends: L10-02 · verify: alias tests print the notice once
- [x] L13-07: First-run detection: any `clitwy` invocation that finds unmigrated 2.x state prints a one-line prompt to run `clitwy migrate`, and `clitwy migrate --auto` runs when the 3.0 shim of a missing `mcx-*` name is called · depends: L13-02 · verify: test with a 2.0.1 home fixture prints the notice once per session
- [x] L13-06: Platformdirs id `com.twardoch.clitwy` with a read fallback to `com.twardoch.clitw` · depends: L1-02 · verify: the old overlay file is still read

## Lane L14: docs, packaging, release (W4)

Owns: `README.md`, `CHANGELOG.md`, `DEPENDENCIES.md`, `src_docs/md/*` (except adr and agents), `pyproject.toml` deps/extras, `test.sh`, CI workflows.

- [x] L14-01: DEPENDENCIES.md: record why each dependency added by earlier lanes (pydantic L0-06, keyring L3-02, CLI framework and rich L10-01, tomlkit L8-02, the gui extra L11-02) was chosen · depends: W3 · verify: `uv sync` and `uv sync --extra gui`; every `[project.dependencies]` entry has a reason
- [ ] L14-02: Docs pages: getting started (CLI and GUI), one page per backend, profiles/secrets/env, agents and skills, migration, Python API · depends: W2 done · verify: `properdocs build --strict`; every command shown is tested in `test.sh`
- [x] L14-03: README under 200 lines with the hub overview and three-way examples (CLI, Python, GUI) · depends: L14-02 · verify: `wc -l` < 200; examples run in `test.sh`
- [x] L14-04: `test.sh`: offline suite, isolated-wheel acceptance, README examples; optional marked suites · depends: L10-04 · verify: `./test.sh` green
- [ ] L14-05: CI matrix (macOS, Windows, Linux) for offline tests plus GUI smoke tests; marked suites on demand · depends: L12-10 · verify: CI green
- [x] L14-06: Release audit: the wheel contains no vendor code, license files for the vendored static assets, catalogs carry provenance; version 3.0.0 through a hatch-vcs tag (on user request) · depends: all lanes · verify: an audit script passes; `uv build` succeeds

## Lane L15: independent verification (end of every wave)

Owns: none; read-only, reports into WORK.md.

- [x] L15-01: W0 review: contracts cover every backend's needs (check against PLAN §4 and the lane items) · depends: W0 · verify: verifier sign-off in WORK.md
- [x] L15-02: W1 review: full suite, Ruff, docs build; grep checks (mcp2cli internals only in the adapter, single atomic(), no baked.json outside the registry) · depends: W1 · verify: sign-off with command outputs
- [x] L15-03: W2 review: secrets never in agent configs or logs (grep a temporary HOME after an expose of every backend); write gating works; no shell execution of registry strings · depends: W2 · verify: sign-off
- [ ] L15-04: W3 review: GUI security (token, origin, CSRF, masking), performance targets, accessibility report · depends: W3 · verify: sign-off
- [x] L15-05: W4 review: a 2.0.1 → 3.0 migration on a copy of a real home directory; isolated-wheel acceptance; release audit · depends: W4 · verify: sign-off; only then move ticked items into CHANGELOG.md
