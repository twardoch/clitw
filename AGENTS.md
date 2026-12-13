---
this_file: AGENTS.md
---

# Working on clitwy

## Start with the running package

Read README.md, WORK.md and CHANGELOG.md for usage, verification and release history.
The architecture decisions under `src_docs/md/adr/` describe the 3.x target.
Preserve existing commands and Python imports while migrating each feature.

- `src/clitwy/cli/` dispatches the CLI. `api.py` supplies the Python API.
  Keep wrappers thin and exercise both entry points when shared behaviour changes.
- `mcp/` and `openapi/` inside the package contain integrations and their
  `catalog.json` files. Check `services.yaml` for service metadata and
  `catalog/health.json` and `health/` for provider checks.
- The wheel exposes `clitwy` and `mcx`. Test `shims.py`, `builders.py` and
  `services/migrate_service.py` together when changing launchers. Hatch VCS generates
  `src/clitwy/__version__.py` from Git history.
- Edit the packaged skills in `skills/`, the ProperDocs pages in `src_docs/md/`
  and MaterialX navigation in `src_docs/mkdocs.yaml`. The built site lives in `docs/`.

## Verify from the repository root

Use Python 3.12 or later and uv. The temporary site directory keeps the tracked
documentation intact during review.

```sh
uv run clitwy --help
uv run python -c "from clitwy import catalog, run; assert catalog()"
uv run pytest -q
uv run --group docs properdocs build --strict -f src_docs/mkdocs.yaml -d "$(mktemp -d)"
uv build
```

Use four spaces, type hints and snake_case. Add success and failure cases in
`tests/test_*.py` using local fixtures. Keep credentials, private paths and user
configuration out of fixtures, examples, reports and patches. Include the
commands and results in the change summary.

## Keep upstream sources separate

`vendor/` is Git-ignored and optional. Runtime code, builds, tests and CI must
never read it. Use only committed catalog data and fixtures. Maintainers may
consult pinned checkouts during an explicit catalog refresh. Record provenance
and licences, and keep upstream code out of the wheel.

Treat `vendor/mcp2cli/` and `vendor/CLI-Anything/` as read-only references.
`vendor/opencli` and `vendor/thenavidm` are symlinks into `fontlab-zooco/vendor/`.
Changes through either link affect another repository. At the issue 102 baseline:

- OpenCLI has 171 distinct sites in `opencli/cli-manifest.json` plus separate
  `opencli-plugin-flow` and `opencli-plugin-gsc` repositories.
- Count all 39 thenavidm repositories. WhatsApp wraps Go via
  `whatsapp-mcp/npm/package.json`. Instagram uses `instagram-mcp/pyproject.toml`
  and the Python distribution `thenavidm-instagram-mcp`.
