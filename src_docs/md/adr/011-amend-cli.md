---
this_file: src_docs/md/adr/011-amend-cli.md
---

# ADR-11. Typer command dispatch

Use Typer with Rich for the CLI. Keep [shared services](004-services.md)
independent of the terminal. Commands with specialised 2.x argument parsers
continue to delegate to them, including the bulk authorization sequence.

The Python 3.12–3.14 comparison tested Typer 0.29.3, Click 8.5.1 and
Cyclopts 5.7.5 with empty arguments, leading hyphens, literal `--` and
provider help. Typer and Click preserved every argument. Typer provides
Rich help, a completion installer and a test runner. Cyclopts intercepted
provider help and consumed the separator. Use Typer's own Context and
CliRunner to stay compatible with its bundled Click implementation.

## Forwarding provider arguments

The `run` command stops parsing options at the provider name.
In `clitwy run --profile work opencli:hackernews top --help`, the provider
receives `top --help`. A literal `--` after the provider name is forwarded.
Use `clitwy run --help` for wrapper options.

`clitwy catalog --json` retains the 2.x mapping of command names to descriptions.
Use `clitwy catalog --all --json` for all provider IDs, or
`clitwy catalog --backend navidm` for one backend.

An uninstall excludes the launcher from future setup. Only an explicit
`clitwy install --restore NAME` lifts an MCP or OpenAPI exclusion. If the
install fails, the provider remains excluded.

## Shell completion

Run `clitwy --show-completion` in Bash, Zsh, Fish or PowerShell to inspect
the script. Run `clitwy --install-completion` in that shell to install it,
then start a new shell. Installation can change shell startup files.
The offline tests generate the four scripts without editing shell profiles.
