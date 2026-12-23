---
this_file: CHANGELOG.md
---

# Changelog

## Unreleased

- Fixed on Windows: installed OpenAPI commands printed nothing, `npx` and other `.cmd` tools were not found, linked agent skills counted as modified, the migration notice appeared on every run and `clitwy gui` could hang on exit. Arguments containing `& | < > ^ %` or a line break are refused for `.cmd` tools, because Windows would interpret them. **Known limit:** URLs containing `&` or `%` therefore do not work with `npx` connectors on Windows.
- The dashboard's catalog search now picks up text typed before the page finished loading.
- When the last OpenCLI site moves from clitwy's npm copy to a newer one, such as Bun's, clitwy prints the old copy's path and the command to remove it. `install` and `upgrade` never remove an OpenCLI, and work when npm is missing or its prefix changed, as long as a compatible copy exists.
- `clitwy uninstall opencli:SITE` deletes the npm copy only if it is provably the one clitwy installed: same version, same real folder and not used by another site. It no longer fails when npm is missing or its prefix changed. It leaves alone a copy you put in its place, a link to your own checkout, and whatever a moved prefix link now leads to. So is one installed by clitwy 3.2.1 or older, which `upgrade` now leaves as it is too.
- Installing a site no longer overwrites an OpenCLI 1.x that npm already has.
- OpenCLI is installed with Bun as `@jackwener/opencli@2.1.0 - 2`, because `bun.cmd` on Windows cannot take `^2.1.0`.
- The Vexy, Flow and GSC guides link adapters into `~/.opencli/clis`, as OpenCLI 2.2 requires.

## 3.2.1

- Fixed `clitwy install opencli:SITE` installing OpenCLI 2.1.0 through npm in front of a newer copy. It now uses any compatible 2.x already on the machine, from npm or Bun, and leaves that copy alone. It installs a copy only if there is none, and `upgrade` never downgrades one.
- Moved the OpenCLI inventory to 2.2.0: 176 sites and 1277 commands (956 read, 321 write). New sites: `hongguo`, `ohpm`, `tencent-map`, `threads` and `unicloud`. `deepseek new` now counts as a write and needs `--allow-write` in checked mode.

## 3.2.0

- Added the `clitwy.opencli` Python API and made `clitwy opencli run` a replacement for any `opencli` command, with the same streams and exit codes. It installs OpenCLI through Bun, and Bun through bun-wheel, when missing, and runs OpenCLI under Bun when Node.js is absent.
- **Changed: `clitwy opencli run SITE COMMAND` no longer blocks writes by default.** Start with `--allow-write`, or put `--profile` or `--json` before `opencli`, for the previous checks, stored environment and secret masking. `--profile` after `run` now names an OpenCLI profile. `clitwy run opencli:SITE` is unchanged.
- Added `clitwy opencli setup`, `profiles` and `use NAME [--site SITE]`. With several Chrome profiles connected, clitwy asks which to use or lists the ways to choose. A name that is not connected fails at once instead of hanging.
- Fixed `clitwy opencli setup-extension` with OpenCLI 2.2, with Bun installations and with several connected profiles. It can add the extension to a chosen Chrome profile and prints the connected profiles.
- The newest compatible OpenCLI is used when several are installed. The error for a missing one no longer suggests installing an unrelated site.
- `clitwy opencli plugin` explains how to link adapters on OpenCLI 2.2, which removed that command.

## 3.1.1

- Pinned the Vexy inventory to 1.0.4 (228 commands): adds read-only `vexy-saldeo transactions` and `statement-index`.

## 3.1.0

- Added an offline inventory of the Vexy OpenCLI plugin at 1.0.3 (85 sites, 226 commands, including `vexy-mellow` and Kling `invoice-pdf`): `clitwy opencli vexy [SITE]`, `clitwy.api.vexy_commands()` and `scripts/importers/vexy.py`. Plugin calls now get their own `--timeout` plus 30 seconds, and Mellow reads get 60 or 90 seconds.
- Added `openapi:fizen-company` with eight read-only commands for a company's own data. It uses `FIZEN_COMPANY_API_KEY` separately from the Open Banking credentials.

## 3.0.0

- Added Fizen company MCP with OAuth (`mcx-fizen-mcpo`) and Fizen Open Banking (`mcx-fizen-apik`) with `FIZEN_API_KEY` and `FIZEN_TOKEN`.

- OpenCLI commands can use a pinned Bun installation on PATH when npm lacks the package, even when the desktop launcher appears first. npm installations still take precedence.

- Added Vexy 0.1.0 to the optional OpenCLI plugin pins and documented billing, statement and Saldeo commands. Wise and PayPal statement downloads now have 90 seconds to finish. OpenCLI masks inherited `VEXY_INVOICE_URL` and `VEXY_SALDEO_PRIVATE` values during discovery and execution.

- Added a count-only inventory audit with `clitwy info --file FILE --coverage`. A single exact bundled MCP reference can now resolve a record when command and variable mappings are absent.

- Added `clitwy opencli commands [SITE]` to list runtime additions and their read or write access. Site queries request only the matching pages. The OpenCLI guide covers plugins with multiple sites and helper-based registration.

- Signing out of a copied thenavidm profile now removes its reference to the original profile’s credential while leaving the original signed in. Job events reject nonfinite numbers so replay preserves the data.

- Added runtime execution for Flow and GSC. Checked the access level and live help for all 22 commands. Regenerated the 39 thenavidm records from pinned sources and corrected the Flodesk authentication setting.

- Preserved 2.x launcher and metadata compatibility, added one-time migration guidance and made credential import opt-in. The upgrade rehearsal verified all 382 public launcher hashes and zero changes on rerun (L13-03 through L13-07).

- Documented dependencies and the hub workflows. The offline suite, isolated wheel, GUI startup, 69 documentation examples, 717 catalog records and two asset licenses passed local checks (L14-01, L14-03, L14-04, L14-06 and L15-05). No release tag was created.

- Added optional loopback administration with catalog filters, provider installs, profile and environment editing, agent previews, skills and live job logs. Chrome discovered six operations after installing Countries and wrote a Codex skill in a temporary home. The wheel includes pinned assets and both licenses (L9-06, L11-02 through L11-09, L12-01 through L12-09).

- Fixed browser form submission with strict origin checks, stopped nested processes on cancellation, isolated unreadable agent configurations and made copied environment commands prompt for values.

- Added 171 OpenCLI sites with 1,226 commands, 39 thenavidm connectors and 108 CLI-Anything records. The installed wheel searched 717 providers in 50 ms and kept all 398 2.x entries in the Python catalog. Of the 108 CLI-Anything records, 84 have automated installers, 19 require manual setup and five are bundles (L1-07, L4–L6).

- Added eight client configuration adapters, ownership checks, backup and restore, MCP transport bridging, and skill publication and sync (L8, L9-01 through L9-05, L9-07 and L9-08). Independent review checked all seven backends for secret exposure in an isolated home (L15-03).

- Added Typer commands, Python services and shell completions. Wheels expose only `clitwy` and `mcx`. An isolated upgrade restored seven commands and the next migration made no changes (L10, L13-01, L13-02).

- Selected Starlette for the optional web interface after measuring three stacks (L11-01).

- Verified tenant-specific OpenAPI installs and upgrades, matching receipts before launch or removal, and local and stdio catalog status. All 423 tests passed in the W1 integration run (L2-05, L15-02).

- Added local, MCP and GraphQL backends and upgrade checks (L2-04, L2-06, L2-08, L2-09). The isolated wheel discovered two Cloudflare Docs tools and six Countries GraphQL commands.

- Isolated named OAuth profiles and added opt-in keyring storage (L3-04 through L3-06). Tests verified that a locked store reports failure without exposing the underlying exception.

- Recorded the OpenCLI 2.1.0 contracts, including pagination and unsupported JSON options. All six fixture replay tests passed (L4-01).

- Protected standalone launchers from conflicting state directories and prevented user catalog records from replacing bundled identities. Preserved all 398 legacy views in the merged catalog (L1-02, L1-03).

- Registered provider quirks under canonical and historical names. Moved health probes into a package with the same 135 recipes (L2-03, L2-07).

- Added profile management and masked environment import and export. Malformed imports fail before writing and validation errors hide private values (L3-03, L3-07, L3-08).

- Checked application discovery against 69 CLI-Anything harnesses and added platform-specific prerequisite instructions (L7-03, L7-04).

- Centralised atomic writes and registry reads. Added cancellable subprocesses and job streams with redaction and replay (L1-01, L1-04 through L1-06). All 29 job and process tests passed, including serialized JSON secrets.

- Isolated mcp2cli hooks, tested the pinned API and prepared local upstream drafts (L2-01, L2-02, L2-10).

- Added file and keyring secret stores (L3-01 and L3-02). Tests used simulated keyring backends.

- Verified Node and browser detection and an isolated uv tool lifecycle (L7-01, L7-02, L7-05). Recorded a Bluesky connector contract and documented client configuration paths (L5-01, L8-01).

- Captured the 2.x command and Python compatibility fixtures, updated contributor guidance and published ten architecture decisions in the documentation sources (L0-02, L0-03, L0-09).

- Added provider, install, profile, job and error models and backend and secret-store protocols. Independent review verified exact preservation of install fields for all 398 legacy catalog records (L0-06 through L0-08, L15-01).

- Fixed health checks for empty legacy launchers and trailing blank lines. An anonymous read returning HTTP 500 is now inconclusive.

- Recorded the 2.x baseline of 185 passing tests and pinned the source revisions for 44 repositories. Added six optional pytest markers to keep the default suite offline (L0-01, L0-04, L0-05).

- Added Octen's hosted search MCP as `mcx-octen-mcpk`.

- Added `clitwy check` to report live connectivity, authentication and remaining balance across installed provider commands using bundled probes.

- Added the Magnific OpenAPI preset as `mcx-magnific-apik`, including support for the URL-encoded background removal request.

## 2.0.0

- Added `clitwy mcp install --stdio NAME EXECUTABLE` for local MCP executables.

- `clitwy mcp install` now exports installed commands to the default bin directory. Use `--bin-dir DIR` to override it.

- Added the Neural Analog OAuth MCP preset as `mcx-neuralanalog-mcpo`.

- Renamed the main executable to `clitwy`. Use `clitwy auth NAME` for one provider or `clitwy auth all --skip-through NAME` to resume a bulk run after the named service.

- Added `clitwy uninstall NAME` to remove a local binding and exclude it from future setup, including when older configurations are imported.

- Added 100 more hosted MCP presets, with distinct aliases where a service already has an OpenAPI shortcut. Bundled MCP bindings support Basic authentication, multiple credential headers and provider-specific authorization prefixes. OAuth discovery handles metadata published at the same-origin parent path.

- Moved the bundled OpenAPI presets from TSV to JSON. Both MCP and OpenAPI now ship their definitions in a file named `catalog.json`.

- `clitwy groups` needs no arguments: it lists servers by default, and it finds the MCPProxy directory itself. It checks `--bridge-dir`, then `CLITW_MCPROXY_DIR`, then the last `--bridge-dir` that held an `mcp_config.json` (remembered in the clitw data directory), then `~/.mcpproxy`. A remembered directory that has lost its configuration is ignored with a warning.

- Added `--md` Markdown output to `clitwy info`, `clitwy search`, `clitwy catalog`, `clitwy groups list` and `clitwy groups tag`. Each result has its own heading and labeled details.

## 1.0.4

- Keep disabled MCP bindings disabled when updating their stored launcher to the renamed package.

## 1.0.3

- Renamed the Python distribution and import package to `clitwy`. Install it with `uv tool install clitwy` and import `catalog` and `run` from `clitwy`. The `tw` command and the `com.twardoch.clitw` service metadata directory retain their names.

## 1.0.2

- Tagged web research providers so the documented `tw search --tag research` example returns matches in a clean installation.

## 1.0.1

- Added offline `tw info` and `tw search` for humans and coding agents. Service records include descriptions, tags, documentation and available provider pricing. Dated quotes identify the billing unit and source.

- Added per-user service metadata in the platform data directory. Existing envinfo inventories can supply notes, tags and personal costs. JSON output identifies the source of each field.

- Retired the discontinued LMNT speech-generation service.

- Corrected OAuth client authentication during both code exchange and refresh. A provider that uses HTTP Basic receives the client credentials once.

- Raised the event limit for Higgsfield discovery to 8 MiB. Guided login now reports a saved grant separately when discovery still needs verification.

- Named provider commands now identify the interface and authentication method. Offline migrations update owned launchers and their PATH exports.

- Added standalone builders for MCP and OpenAPI provider executables, guided MCP browser login, and an authentication command for the installed inventory. Run `tw auth --list` to inspect OAuth and API key status.

- OpenAPI setup now reports unusable bundled schemas as skipped and continues installing other providers. Bulk setup preserves existing user-configured bindings. Recipes needing a deployment URL require a named install with `--base-url`.

- Removed 12 unusable OpenAPI presets and their package launchers. The catalogue contains 235 defaults and 22 recipes for manually configured deployments.

- Added the `tw` CLI, the `clitw.catalog()` and `clitw.run()` Python interfaces, and named provider commands generated during package builds.

- Ported the MCP and OpenAPI installers and read-only try commands. Both write to a clitw-specific state directory. Bundled catalogues use public provider definitions. Custom servers and account configuration can be supplied at installation or invocation.

- Added the server-group and doctor utilities, the provider skill, and the ProperDocs/MaterialX site.

- Added source and wheel builds with tag-derived versions, a local tag preview command, and offline integration and packaging tests.
