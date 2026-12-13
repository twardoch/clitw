---
this_file: src_docs/md/adr/010-registry.md
---

# ADR-10. Treat registry data as untrusted

**Target for clitwy 3.** Never pass an upstream install command to a shell.
Build argument vectors from structured fields. For a CLI-Anything harness,
pass `tool`, `install` and the following single package argument to `uv`,
substituting the pinned commit and validated app name.

```text
git+https://github.com/HKUDS/CLI-Anything.git@<pinned-sha>#subdirectory=<app>/agent-harness
```

For public registry entries, allow only npm, uv, pipx, brew and cargo.
Validate the full package name against the selected manager's allowed
pattern. Set `CLI_HUB_NO_ANALYTICS=1` for any invocation of cli-hub.

Require `--allow-write` or explicit profile permission for OpenCLI adapters
marked `access: write`. Pass `<SVC>_READ_ONLY` and `<SVC>_CONFIRM` from the
profile to thenavidm tools. Default new agent exposures to read-only.
