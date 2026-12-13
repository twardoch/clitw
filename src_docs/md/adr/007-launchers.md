---
this_file: src_docs/md/adr/007-launchers.md
---

# ADR-7. One command tree and one launcher mechanism

**Target for clitwy 3.** Replace the handwritten router and separate parsers
with one command tree for help, dispatch and completion. Evaluate Typer
with Click's `CliRunner` against existing command behaviour before choosing
the framework.

Keep existing entry points through the transition. Before retiring per-provider
wheel scripts in 3.0, verify that `clitwy migrate` regenerates launchers for
every installed and exported name. The wheel then supplies `clitwy` and
its alias `mcx`.

For each installation, create a launcher in the bin directory using the
`mcx-<name>` or upstream binary name. It executes `clitwy run <name>` with
the user's arguments. This keeps command resolution in one place while
preserving existing shell scripts.
