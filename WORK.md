---
this_file: WORK.md
---

# Implementation and verification

## 2026-12-23 — OpenCLI ownership proof

Receipts for clitwy's npm copy now store the resolved prefix and script. One check, `_is_ours`, requires that the script still resolves there and has the recorded version. Only then can uninstall delete it, with an explicit `--prefix`. Older receipts stay valid but never lead to deletion or replacement. Tests cover the 1.x layout, a moved prefix link, a checkout linked over the package, another spelling of the path, missing npm and older receipts. npm was simulated throughout.

With `GITHUB_ACTIONS=true`, 710 tests passed in shards, plus 40 GUI and 9 browser tests. Ruff and the strict docs build are clean. The hosted run, including Windows, is still to come.

## 2026-12-23 — hosted CI

Linux and macOS failed because Typer forces styled help under `GITHUB_ACTIONS`; seven failures reproduced locally with that variable and pass now. The Windows job was meant to run four portable test files, but Git Bash reports `OSTYPE=cygwin` instead of `msys`, so it ran the whole suite. The fixtures are ported and the suite stays whole there. The fixes for Windows were tested on macOS by simulation only. `test_groups_unix_socket_get_and_patch` is skipped on Windows, where Python has no Unix socket server.

After an independent review, `install` and `upgrade` of an OpenCLI site never remove a copy. clitwy treats a copy as its own only if it installed it, or if the version still matches its receipt. When the last site leaves clitwy's npm copy, it prints the copy's path and the removal command. Tests cover a copy replaced by the user, a linked prefix, a changed prefix and missing npm.

Bun gets the range `2.1.0 - 2`, because `bun.cmd` on Windows cannot take `^2.1.0`. Bun 1.5.0 accepted it in a dry run. Known limit: on Windows, `npx` connectors refuse arguments with `&` or `%`, which includes most URLs with a query.

`GITHUB_ACTIONS=true ./test.sh` passed 697 tests, the wheel audit, the dashboard and 78 installed examples. The browser suite passed 9 tests, the other GUI tests 40. Hosted CI passed at b476a21.

## 2026-12-23 — OpenCLI 2.2.0 inventory and reuse of existing copies

Regenerated the site inventory from the upstream v2.2.0 tag (b5f7624). Its `cli-manifest.json` is byte-identical to the one in the npm package. No site or command disappeared and no other provider changed. The recorded fixtures stay at 2.1.0, the oldest supported version; the node suite runs the pinned one.

`./test.sh` passed 660 tests, the wheel audit and 78 installed examples. With no Bun copy on PATH, the node suite installed and removed 2.2.0 through npm and discovered the 228 Vexy commands from a linked folder. Six thenavidm install tests in that suite (`test_isolated_global_lifecycle`) fail, and fail the same way on the previous commit.

## 2026-12-23 — OpenCLI replacement and Python API

Added `src/clitwy/opencli.py` and rebuilt `clitwy opencli run` on it. Checked against OpenCLI 2.2.0 with three connected Chrome profiles: a public read, a browser read with an explicit profile, the ambiguous and unknown profile cases, `setup-extension`, `profiles` and `commands`. An unknown profile name fails in about one second; OpenCLI alone was still waiting after 40. OpenCLI and its daemon started under Bun with Node.js absent from PATH, and one browser command succeeded. bun-wheel was installed with uv into a temporary folder. Not exercised live: installing the extension from scratch, the pip fallback, Windows and Linux.

An npm copy of the pinned 2.1.0 had shadowed a newer Bun copy after a user followed the old "Install OpenCLI with clitwy install opencli:hackernews" message. Lookup now prefers the newest compatible version.

## 2026-12-18 — Vexy inventory and Mellow

Repinned Vexy to 1.0.4 (9bcd154): 85 sites, 228 commands, still three writes (Saldeo `transactions` and `statement-index` added, both read-only).

Repinned Vexy to the released 1.0.3 (f272fbc, GitHub release v1.0.3), which adds Kling `invoice-pdf`: regenerated inventory has 85 sites and 226 commands, still three writes.

Pinned Vexy 1.0.2 plus the unreleased Mellow adapter at 2cae572. The published 1.0.2 package lacks it. The revision adds the read-only `vexy-mellow` site (`invoices`, `tasks`, `invoice-pdf`). `scripts/importers/vexy.py` exported the pinned commit with `git archive` and loaded every root module through OpenCLI 2.1.0's own registry in Node: 85 sites and 225 commands, with the three SaldeoSMART writes as the only writes. `clitwy opencli vexy` and `clitwy.api.vexy_commands()` read the packaged inventory without starting OpenCLI. `run_plugin` now takes per-command limits from it: a command's own `--timeout` plus 30 seconds (at most an hour), 90 seconds for Wise and PayPal statement downloads, 60 for Mellow `invoices` and `tasks` and 90 for `invoice-pdf`. The bundled provider catalog is unchanged. No site was contacted. Mellow is untested against a signed-in account (L4-12), and the pinned commit is local until the plugin repository is pushed.

`bash test.sh` on this commit alone passed 616 tests with 69 deselected, the wheel audit of 719 providers, the dashboard and 75 installed examples. Strict ProperDocs and Ruff passed.

## 2026-12-18 — Fizen Company API

Added the packaged read-only `openapi:fizen-company` schema. The live public resource index matched all eight paths. Loopback calls verified all eight commands with dummy credentials, including path and query arguments, the Bearer header and isolation from the developer key and token. No private Fizen data was requested.

`bash test.sh` passed 605 tests with 69 deselected, the wheel audit, dashboard and 76 installed examples. Strict ProperDocs, Ruff, Python catalog, CLI discovery and independent review passed. Search amount and date filters and spending date filters lack published parameter names. Confirm them before extending the schema.

## 2026-12-18 — Fizen

Added `mcp:fizen` and `openapi:fizen`. Verified the live MCP 401 challenge and OAuth metadata. In an isolated home, installed both presets and listed 43 commands from the live schema. The two bundle payment initiation routes use top-level arrays, which the current adapter omits. A loopback wrapper using the catalog headers sent both dummy credentials and the AIS operation type to `GET /banks/list`. Browser consent and authenticated production access remain untested.

Fixed nine baseline formatting failures by comparing parsed catalog data and restoring escaped Markdown fixtures. `bash test.sh` passed 604 tests, with 69 deselected, plus the wheel audit, dashboard and 73 installed examples. Strict ProperDocs, CLI help, Python catalog checks, Ruff and independent review passed.

## 2026-12-14 — installed launcher and Bun discovery

Reproduced the missing `jsonc_document` import in an older editable Python 3.13 installation. Restored the declared dependency and verified a separate editable uv tool installation with all 54 packages compatible. The next failure came from checking only npm when the active OpenCLI package was installed by Bun.

The regression failed before ac5001a and passed afterward. Both launchers returned the same three read commands for `clitwy opencli commands vexy-openai`. Confirmed invoice help without accessing account data. The offline suite passed 603 tests, 70 installed examples, the dashboard and wheel checks. Ruff, formatting, strict docs and independent review passed.

## 2026-12-14 — Vexy OpenCLI plugin

Verified the Apache-2.0 Vexy 0.1.0 plugin at 8ba78f29a75f3c8b595fda5eab36bd5987d97fc5 with OpenCLI 2.1.0. A local Git archive and a separate GitHub installation produced identical discovery results. All 84 sites and 222 commands matched the JavaScript registry and JSON help, with 219 reads and three writes. The GitHub installation also passed update and removal. Vexy remains external to the bundled catalog.

The named browser profile reached command help. All three Saldeo writes required explicit permission even to inspect help. No account data, exports or submissions were requested. Synthetic tests cover inherited secret masking and the 90-second limit for Wise and PayPal statement downloads. The plugin's Bun suite passed 501 tests. The isolated Node and network test installed the pinned revision, checked discovery and write protection and removed the plugin. Run it with `./test.sh "node and network"` alongside any other tests marked with both.

The offline suite passed 602 tests. The installed wheel passed 70 examples, the loopback dashboard check and the audit of 717 providers and two licensed assets. Ruff, formatting, strict docs and independent review passed.

## 2026-12-13 — main integration and private inventory support

Fast-forwarded main through the 89 issue 102 commits at d33f2ac. Compared the in-flight provider checks with their baseline, preserved drafts locally and verified branch ancestry before removing the merged worktree.

Added a count-only inventory audit and exact MCP catalog fallback. The private overlay reached 11 additional bundled services. Installed state is excluded from coverage. No input metadata was copied into the distribution.

Three staged plugins on OpenCLI 2.1.0 exposed 279 commands across 86 sites, including six writes. Two helper-based entries required bundling in the staging copy. Verified discovery, named-profile help and the exact filtered result without running account actions. One site lookup fell from 8.16 seconds to 0.71 seconds on this machine.

After updating the compatibility check for the additive help option, the original 2.x fixture remained unchanged. Python 3.12 passed 597 offline tests and 70 installed examples. Python 3.14 passed 79 focused checks and 47 functional browser tests. The wheel audit verified 717 providers and two licensed assets. Ruff, formatting, strict docs and independent review passed. Hosted CI and consistent first paint remain open in PLAN.

## 2026-12-03 — Octen MCP and installed provider checks

Added and installed `mcx-octen-mcpk`. The hosted MCP server returned 21 tools. Its monitor-list read accepted the configured key and returned HTTP 401 for a deliberately invalid key. The same read passed from an isolated wheel installation. The public Octen API has no balance endpoint. The optional billable Pulse Search probe was tested with a fixture and left unrun against the live account.

Added `clitwy check` with 135 bundled recipes, including 99 balance or quota reads. It covers registry bindings and the active `mcx-*` launchers on PATH, including legacy wrappers. It reports authentication and balance as unknown when available evidence is insufficient. All 185 tests, targeted Ruff checks, the source and wheel build, and the strict documentation build passed.

The final live run covered all 432 installed names in the registry and on PATH. It reported 119 verified, 98 failed and 215 inconclusive, with 388 reachable upstreams and 67 positive balances or quotas. The independent re-review passed.

## 2026-11-30 — Magnific OpenAPI CLI

Installed `mcx-magnific-apik` on PATH. The launcher lists all 534 operations in the published spec. The authenticated resource search returned HTTP 200, and a loopback test verified the form encoding used by background removal. All 171 tests passed, and the source distribution and wheel built successfully.

## 2026-11-30 — clitwy 2.0.0 release preparation

Updated the upgrade guide, MCP installation reference and packaged agent skill. The strict documentation build produced five HTML pages with 110 verified local references, the Pagefind index and matching sitemap files. All 170 tests passed, including the distribution tests. The source archive and wheel built successfully.

## 2026-11-30 — Default bin export for MCP installs

`clitwy mcp install` now exports managed launchers using the standalone builder's default bin directory. Verified that a fresh install exported ResolveMCP and that the command on PATH listed 18 tools and reported Resolve 21.2. Reinstalling was idempotent. CLI tests cover custom export directories, occupied destinations, and offline migration. All 170 tests, targeted Ruff checks, and the strict documentation build passed.

## 2026-11-30 — Local stdio MCP installation

Added `clitwy mcp install --stdio NAME EXECUTABLE`. Using a temporary registry, the installed DaVinci Resolve MCP executable listed 18 tools, passed `clitwy mcp try`, and reported Resolve 21.2 through `get-resolve-status`. The standalone builder also exported a working launcher. All 168 tests passed with `uv run --no-sync python -m pytest -q`. Targeted Ruff checks, the source and wheel build, and the strict documentation build passed.

## 2026-11-30 — Neural Analog MCP

Added `mcx-neuralanalog-mcpo` to the bundled catalog. Verified CLI lookup and installation in an isolated registry, live OAuth discovery, and the expected HTTP 401 from unsigned tool discovery. All 165 tests passed.

## 2026-11-28 — ElevenLabs MCP retirement

Removed `mcx-elevenlabs-tools-mcpo` from the local registry, PATH and bundled catalog. Verified that importing an older config cannot reinstall the MCP binding and that the ElevenLabs OpenAPI launcher is available. All 165 tests and Ruff checks passed.

## 2026-11-28 — CLI rename, auth resume and uninstall

Refreshed the existing editable installation. The shell resolves `clitwy` and the wheel exposes the new entry point. Verified single-provider auth and inclusive bulk resume in temporary state, including resume after uninstalling the named marker. Uninstalled `mcx-mailersend-mcpo` from the active registry and verified that reimporting the existing MCPProxy configuration cannot reinstall it. The bundled MCP catalog and generated wheel omit that binding. All 164 tests passed, along with Ruff and the strict ProperDocs build.

## 2026-11-27 — MCP provider research

Added 102 public hosted MCP presets and extended the local proxy inventory with 104 registrations. Discovery checks through the installed proxy reported 74 ready connections and 30 OAuth sign-ins pending. Reviewed 652 environment records and preserved the original fields and registrations. Added multiple named authentication headers, Basic authentication, provider-specific authorization prefixes and OAuth metadata discovery at the same-origin parent path. New presets with overlapping service shortcuts use distinct legacy aliases. All 160 tests passed, including wheel metadata and catalog integrity checks. Direct `tw run --list --json` discovery passed for fal, Cloudinary Video, EmailListVerify, Treg and UnoRouter with an explicit dotenv source.

## 2026-11-27 — OpenAPI JSON catalog

Migrated all 257 OpenAPI presets to `src/clitwy/openapi/catalog.json`. Compared every provider and probe field, provider order, and 259 legacy aliases against the original loader. All 152 tests passed. Built a wheel from the source distribution and installed it in a fresh environment. Its Python catalog matched the baseline and `tw catalog openapi --json` listed all 257 entries.

## Markdown output

Verified per-tool headings on catalog, info and search, including price details and sorted results, and checked the group and tag listings. The strict documentation build passed.

## 2026-11-24 — clitwy package rename

Updated installation instructions, Python examples and the agent skill for the `clitwy` package. Existing shell examples use `tw`. Service metadata stays under `com.twardoch.clitw`, and the repository and documentation URLs retain the `clitw` path. Verified `clitwy.catalog`, `clitwy.run` and the bundled pricing example through the renamed source package. The strict ProperDocs build passed. Checked the five generated pages, 68 local asset and navigation links, search index, compressed sitemap and links to the renamed skill.

## 2026-11-24 — Service information and search

Added offline lookup for 295 service bindings across MCP and OpenAPI. Human-readable and JSON output share the same data, including tags, billing units, dated provider rates and per-field provenance. The bundled inventory includes 176 first-party pricing links and 22 numeric rates with billing units, dates and sources. Users can supply their own YAML in the platform data directory or select a file per invocation. Removed the retired LMNT default.

Verified the commands from a wheel built from the source distribution. An isolated install exposed 273 provider executables and 22 additional recipes. Tests exercised zero and unknown prices, ambiguous names, tag and text search, legacy inventories, local quote overrides and discovery of installed executables without running them. The strict documentation build passed. A clean installation check of the documented research filter led to 11 tagged research providers and a regression test.

## 2026-11-24 — Standalone providers and authorization

Provider commands encode the interface and configured authentication. The public inventory includes 38 MCP bindings, comprising 20 OAuth, 14 key and four anonymous bindings. The OpenAPI inventory includes 236 ready-to-use presets and 22 additional configurable recipes. The installers can migrate owned executables and their exported names offline.

Verified standalone MCP and OpenAPI commands from an installed wheel on a restricted PATH. An isolated OAuth resource server and identity provider exercised native browser consent, PKCE, the loopback callback and authenticated discovery from a fresh process. A second resource on the same origin received no credential. The built site, Git inputs and distribution archives were checked for local paths, private source files and known credential values. Key setup was exercised in a pseudo-terminal, including hidden input, origin scoping and owner-only storage.

## 2026-11-24 — Skip unusable APIs

Removed 12 presets whose service had closed, whose API hostname no longer resolved, or whose schema identified a different provider. The default wheel now offers 236 OpenAPI provider launchers and 38 MCP provider launchers. The catalogue also retains 24 recipes that require a deployment URL. Bulk setup skips those unless the user explicitly configures them. A failure to refresh a previously working schema preserves its existing binding.

A live bulk install from an empty state directory completed with exit code 0. It created 236 wrappers and explicitly skipped all 24 recipes requiring a base URL. Verified mixed valid and malformed inputs in an isolated installation. The valid API installed and continued to provide command discovery after an unauthenticated request returned HTTP 401. The malformed schema left no wrapper, registry entry or staged snapshot. The wheel contains no retired or tenant-only aliases.

## 2026-11-24 — Initial implementation

Implemented `tw`, its Python API, custom MCP and OpenAPI installations, provider-specific launchers, read-only probes and the four auxiliary commands. The default state directory is separate from existing MCX and mcp2cli installations. The public package contains reviewed service definitions. Private server configurations and credentials are supplied locally.

| Check                          | Observed result                                                                                                                                                                                                                                                              |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Clean Python 3.12 installation | A wheel built from the source distribution installed successfully. It defines 315 console scripts, including `tw`, four utilities and 310 provider launchers.                                                                                                                |
| Public MCP catalogue           | All 38 presets installed in an isolated state directory. A live DeepWiki discovery returned three tools and its selected read passed.                                                                                                                                        |
| Public OpenAPI catalogue       | 271 of 272 installed after correcting the Agno spec and the DocuSign resolver. Those installations exposed 28,359 commands. Thirty need an API base for live operations. The remaining IMDbapi.dev preset has an unavailable public schema and accepts a user-supplied file. |
| Live REST                      | The package returned successful reads from crates.io, the Internet Archive, Cerebras and DocuSign. First use of the crates.io launcher produced parseable JSON containing 53 operations.                                                                                     |
| Offline tests                  | `uv run --offline pytest -q` passed all 34 tests. Ruff lint and format checks passed.                                                                                                                                                                                        |
| Documentation                  | The strict offline ProperDocs build succeeded. Browser navigation and search worked, and all 94 local references across five generated pages resolved.                                                                                                                       |
| Packaging and privacy          | The wheel and source distribution contain the project license. The wheel includes the provider skill. Checks found no private checkout directories, local home paths or known credential values in the audited public artifacts.                                             |
| Versioning                     | hatch-vcs produced a development version from Git. `scripts/auto-gittag-semver` previewed `v0.1.0` using gitnextver.                                                                                                                                                         |

Installation and discovery counts describe generated commands. The live checks exercised selected read-only operations. Provider writes and media generation were outside these checks. The install and live results above came from macOS. Windows launchers were not exercised on a Windows host.

## 2026-12-13 — clitwy 3 hub plan

Wrote `PLAN.md` (architecture decisions ADR-1…10, target layout, core contracts, phases 0–8, tests, risks, coverage matrix) and `TODO.md` (133+ items in 16 subagent lanes across waves W0–W4, each with owned files, dependencies and a verify check). Inputs: read-only surveys of vendor/opencli (jackwener/opencli 2.1.0), vendor/thenavidm (40 connector repos, 19 AGPL), vendor/CLI-Anything (34f5195), vendor/mcp2cli (3.9.0) and the current clitwy tree. A script confirmed that every TODO id cited in PLAN.md exists, no dependency points to a later wave, and file ownership overlaps are only the documented ones. No code changed and nothing was committed.

## Issue 102 baseline

The isolated successor at bfc2707 with the in-flight provider checks passed all 185 tests in 53.13 seconds on Python 3.14.10. Independent review accepted the snapshot and identified two regression cases for follow-up.

## Issue 102 shared contracts and compatibility

The W0 suite passed all 286 tests in 49.43 seconds on Python 3.14. Ruff check and format passed for 68 files. The 48 compatibility tests passed on Python 3.12, 3.13 and 3.14. Independent review confirmed all 54 fixtures reject a one-byte mutation. The strict ProperDocs build produced all ten ADR pages. An isolated Python 3.12 wheel install returned 398 catalog entries in an empty home and loaded the pins and Provider model.

L15-01 approved f843ca6 after correcting URL normalization, missing legacy install fields and package-name validation. Tests round-trip all 140 MCP and 258 OpenAPI install records. Independent review verified all 44 upstream revisions and 43 package manifests. The contributor guide, marker selection, health fixes, typed errors, protocols and compatibility fixtures passed review.

Next are runtime implementations, registry and catalog conversion, profiles and the mcp2cli adapter. No external delivery, live provider, Windows or Linux acceptance is claimed.

## Issue 102 vendor probes

An isolated install of @jackwener/opencli 2.1.0 rejected list --catalog with commander.unknownOption. Plain JSON list returned data.commands, total 1293 and nextOffset 25. The checked-in manifest has 1226 commands. Keep runtime additions separate. The system opencli command is an unrelated OpenCLIApp shim.

The npm registry had 34 of 38 exact thenavidm versions. Built Bluesky 2.1.0, Facebook 0.4.0, TikTok 2.1.1 and YouTube 3.1.0 from git archives of the pinned repositories with npm ci --ignore-scripts, tsc and npm pack. Installed all four tarballs in a temporary prefix. Each CLI reported the pinned version.

Bluesky fixtures in tests/fixtures/navidm/bluesky came from the isolated installation with an empty environment except HOME and PATH. The agent-context fixture retains only identity, framework, binaries, exit codes and settings. Use agent-context JSON for Slipway settings when available. It reported 45 commands. The tools --json invocation returned text. The doctor JSON reported unconfigured with exit 10. No account login was attempted.

## Issue 102 infrastructure

An isolated worktree at 17ef3e7 passed all 377 default tests on Python 3.12 with one optional test deselected. Ruff and formatting passed. An earlier concurrent run saw ten failures while catalog validation and launcher changes were being edited. The isolated run included both fixes.

Separate review then verified that an old standalone launcher kept its original home, duplicate overlay names were rejected, malformed environment imports left the previous state intact, and private validation values stayed masked. The review also checked Safari prerequisite discovery through npx, noninteractive Linux installation arguments, the new health package and canonical provider IDs. A 720-record timing test used synthetic additions. Repeat it with the vendor catalogs before accepting L1-07.

OpenCLI 2.1.0 returned 1,293 unique command names across 13 pages with a limit of 100. Its JSON doctor flag also returned commander.unknownOption. Keep both failure fixtures.

### L3-04 through L3-06 — OAuth storage spike

The default profile retains the original endpoint cache. Named profiles use hashed provider/profile directories. Status reads the local grant without contacting a server. Logout removes the local grant, expiry and client registration for that endpoint in the active store. It does not revoke the remote grant.

With `CLITWY_OAUTH_KEYRING=1`, the adapter subclasses the pinned mcp2cli 3.9.0 storage class. Its three path attributes route to keyring entries because upstream also reads and writes client registration outside the async storage methods. A null backend fails closed. Switching the flag does not migrate or erase the other store. The flag remains opt-in pending upstream hooks and platform testing.

The native provider test uses a fake keyring and an isolated home. It saves a confidential client, access and refresh tokens and absolute expiry, reopens them, checks profile isolation and confirms no files were created before logout. Refresh and logout may create an empty lock file. No real keychain, browser or account was exercised. The selected keyring backend controls its own persistence.

The review reproduction with a locked fake keyring now returns unknown status and a terminal failed logout job without leaking the backend exception. Explicit login and subsequent verification resolve profile environment values in the child process. The combined run passed 85 tests before the locked-keyring fix, followed by 53 focused passing tests including both regression cases. Ruff and diff checks passed.

### Backend checks

The isolated 09c8389 worktree passed 393 tests with one deselected on Python 3.14. A later combined run passed 418 tests with two optional tests deselected. Strict docs, Ruff and formatting passed. CodeGraph identified 16 affected test modules in the original checkout. Anonymous wheel checks reached Cloudflare Docs, crates.io and Countries GraphQL. No authenticated account or browser was used.

### W1 integration sign-off

The Python 3.12 suite passed all 423 tests including the network and slow checks. The final targeted integration rerun passed 28 tests. Ruff, formatting on 110 files, strict documentation and distribution builds passed. Independent review signed off L15-02 after 1b370a9 restored local and stdio status agreement. Only the adapter accesses mcp2cli internals, only the registry names baked.json and the shared filesystem module owns atomic writes. Tenant URLs survive OpenAPI upgrades. Mismatched MCP and OpenAPI bindings survive uninstall attempts. No remote delivery was performed.

L1-07 real catalog timing remains open until the three additional vendor imports land. Next are W2 vendor backends, agents, skills and CLI integration.

## Issue 102 vendor and client integration

The merged wheel returned all 717 providers in 49.65 ms on Python 3.12. All 214 vendor launcher names resolved in independent review. An isolated OpenCLI installation fetched Hacker News, blocked an unapproved write, and loaded Flow and GSC from local sources. The plugins needed esbuild to expose their TypeScript commands. Chrome for Testing 159 with the unpacked extension 1.0.28 connected to OpenCLI 2.1.0 and passed the marked Chrome test. No signed-in browser or account was required.

The 19 marked network, Node, slow and agent tests passed with Homebrew first on PATH. The default npx in this environment points to pnpx. Seven real connector installations included the four unpublished TypeScript builds, Wise, WhatsApp and Instagram. The WhatsApp download returned 404, so the pinned Go build supplied its binary and reported dev. Instagram used the pinned Git source through uv. GIMP installed, upgraded, ran and uninstalled. Other application managers used fixtures. See issues/clianything-drift.md for missing harnesses and skill differences.

Independent W2 review approved agent ownership, profile selection, multi-target preflight, typed exit handling and first-use capture. The synthetic credential was absent from three MCP entries, four skill exposures, their backups and 24 job files. The compatibility pass caught and fixed stale and redirected launcher handling. A real uv tool upgrade from an unpinned installation of the wheel built from the 2.0.1 tag restored seven commands. The crates.io command listed 53 operations. The exact-version install required lifting its pin before upgrade. These were local wheels, without a release or publication.

Windows behaviour remains fixture-tested. The GUI command in the meta-skill still needs verification when the web interface lands.

At 5161f35 the combined default suite passed 539 tests, with 19 optional tests deselected. Ruff, formatting on 154 files, strict docs and the distribution build passed.

## Issue 102 — browser administration at a338a1c

The default suite passed 541 tests during integration. The GUI run passed 47 with one expected private-store warning. On macOS, Chrome measured 176 ms to first contentful paint, a 12 ms catalog request and 68 ms from input to results. Axe reported no serious or critical violations across eight pages in light desktop and dark mobile layouts. Preview and apply also worked without JavaScript.

A separate real browser session installed Countries, discovered six live commands and applied a Codex skill in a disposable home. The local OpenAPI fixture exercised install, discovery, upgrade, removal and restore through GUI jobs. The installed GUI wheel returned HTTP 200 after 816 ms cold and 226 and 212 ms on repeat launches. Both static asset licenses were present. Strict docs, the sdist and wheel build, Ruff and formatting passed.

Independent backend and UI reviews approved the fixes for nested cancellation, invalid agent configuration, secret prompts and form origin checks. A CLI process cannot cancel another process’s GUI job yet (L11-10). Windows process cleanup and the three-platform CI matrix await native runs (L12-10). An inaccessible or reparented descendant may survive cancellation.

The combined run initially exposed a cached keyring warning across test modules. After isolating the fake backend and warning cache in f8ad3d8, 589 tests passed together with 20 optional cases deselected. The wheel GUI also installed OpenCLI 2.1.0. Its REST Countries lookup for Poland returned EMPTY_RESULT, identical to the direct upstream command. The global npm test install was removed and the separate system launcher retained.

## Issue 102 — migration, distribution and vendor acceptance

The vendor audit matched 44 Git revisions. The pinned OpenCLI manifest matched all 1,226 site, command and access combinations. The separate Flow and GSC plugins exposed 19 reads and three writes. Live help matched all 22, Flow listed nine models and no write operation ran. All 39 thenavidm package versions and 111 launcher names matched. Rebuilding 36 agent contexts corrected one Flodesk description. The merged catalog matched the regenerated records.

A wheel installed in an isolated environment returned Hacker News results through OpenCLI and listed 45 Bluesky CLI commands. The generated Codex entry started the Bluesky server under the team profile and returned 30 MCP tools. The test value was masked and absent from the config. The optional node, network, agents and non-GUI slow run passed 19 tests. The 89 selected Python 3.12 checks passed.

Upgraded an unpinned uv tool installation from the v2.0.1 source wheel to a locally versioned 3.0.0 test wheel. The temporary home used copies of the real registries and private launchers, rebased paths, the original file modes, the Wayback spec and temporary export locations. It excluded owner secrets. First-run notices appeared once across two invocations. Dry-run and applied names were identical. The restored 376 provider names and six aliases matched all 382 receipt hashes, the second run changed nothing and Wayback listed one operation offline. An independent reviewer checked the rehearsal. Synthetic credentials covered 325 bindings across 316 default profiles. Separate tests verified dotenv precedence and failure before publication on malformed receipts.

The offline test script passed 587 tests and verified the wheel, loopback dashboard and 69 shell commands or Python blocks across 27 fences. Strict documentation, Ruff and formatting passed. The c2d5658 test wheel repeated the migration and installed examples. Inline plugin build instructions were tested separately. Windows runs portable contracts, examples and browser smoke tests in the workflow. No hosted CI or tag creation took place.

Under heavy host load the dashboard missed the 300 ms first paint budget even after preloading the catalog and removing unnecessary script downloads. Chrome 159 measured 388 ms, a 27 ms request and 80 ms input to results. The Playwright shell measured 412 ms, 29 ms and 79 ms. Both runs passed the other 47 GUI tests. The timing threshold remains unchanged.

## Issue 102 — final review at 5c6e713

The reviewer reproduced a copied Bluesky profile retaining access after logout. Signing out now detaches the copy’s reference and preserves the original credential. Job events also reject nested NaN and infinity values before serialization. All four regression cases failed before the fix and passed afterward. Independent re-review cleared both findings.

Python 3.14 and a clean Python 3.12 clone without vendor checkouts each passed 591 offline tests. The browser suite passed all 47 functional checks in the clean clone. A separate timing check passed once and then recorded 360 ms first paint, a 19 ms request and 69 ms input to results. L15-04 stays open. Seven connector lifecycle tests passed with Homebrew npx first on PATH. The local pnpm shim rejected the version probe.

Ruff, formatting, strict docs and the installed wheel checks passed. The local upgrade rehearsal again verified 382 launcher hashes, zero changes on rerun and 69 installed examples. Of 136 tasks, 131 have verification evidence. PLAN lists the remaining five.
