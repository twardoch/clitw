---
this_file: src_docs/md/adr/002-catalog.md
---

# ADR-2. One schema for catalog data

**Target for clitwy 3.** Keep provider discovery offline. Under
`src/clitwy/catalog/`, merge curated and generated `sources/` files for
`mcp`, `openapi`, `opencli`, `navidm` and `clianything` into `providers.json`.
Move pricing from `services.yaml` to `pricing.yaml` and probes from
`health_catalog.json` to `health.json`. Validate with Pydantic in build tests
and at load time. Reject invalid records with a diagnostic.

An explicit maintainer run of `scripts/refresh_catalogs.py` reads commits or
package versions from `pins.toml` and records `source_commit`, `license` and
`generated_at`. Commit the generated data. Runtime, tests and CI need no
upstream checkout.

At the initial inventory, group OpenCLI commands by 171 distinct manifest
sites and include the Flow and GSC plugins separately. Cover all 39 thenavidm
repositories, including WhatsApp's nested npm wrapper and the Python
distribution `thenavidm-instagram-mcp`. A root-level npm scan misses both.

Keep personal notes, tags, prices and custom providers in a user overlay in
the platformdirs data directory. A catalog refresh leaves those edits intact.
