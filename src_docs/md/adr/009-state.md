---
this_file: src_docs/md/adr/009-state.md
---

# ADR-9. State directories and legacy names

**Target for clitwy 3.** Resolve the state directory in this order to avoid
splitting existing installations across two locations.

1. `CLITWY_HOME`
1. `CLITW_HOME`
1. An existing `$XDG_DATA_HOME/clitw`, used in place without moving it
1. `$XDG_DATA_HOME/clitwy` for a new installation

Route all registry access through `clitwy.core.registry`, which handles file
locking and atomic writes. Preserve the format of `baked.json` because
mcp2cli reads it directly.

Use `CLITWY_*` for new environment variables and accept the old `CLITW_*`
forms with a deprecation notice. Read from the platformdirs ID
`com.twardoch.clitwy`, falling back to `com.twardoch.clitw`. Keep
`mcxadmin-*` and `tw-*` as hidden aliases for one minor release before removal.
