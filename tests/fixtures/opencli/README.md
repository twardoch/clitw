---
this_file: tests/fixtures/opencli/README.md
---

# OpenCLI 2.1.0 stdout

Captured from an isolated npm installation of `@jackwener/opencli@2.1.0`
with Node 26.13.1, an empty temporary home and only HOME and PATH inherited
by the executable. All stderr streams were empty.

| File stem           | Arguments                                | Exit |
| ------------------- | ---------------------------------------- | ---- |
| version             | `--version`                              | 0    |
| list-catalog-error  | `list --catalog -f json`                 | 2    |
| list-0              | `list --limit 100 --offset 0 -f json`    | 0    |
| list-1200           | `list --limit 100 --offset 1200 -f json` | 0    |
| doctor-format-error | `doctor -f json`                         | 2    |
| doctor              | `doctor`                                 | 0    |
| auth-status         | `auth status -f json`                    | 0    |
| hackernews-top-help | `hackernews top --help -f json`          | 0    |
| github-login-help   | `github login --help -f json`            | 0    |
| plugin-list         | `plugin list -f json`                    | 0    |
| skills-list         | `skills list -f json`                    | 0    |
| unknown-command     | `hackernews nosuchcommand -f json`       | 2    |

For plain `doctor` and `auth status` the pinned executable ran under
`node --permission '--allow-fs-read=*' "--allow-fs-write=$HOME"` with
network and child processes disabled to prevent contact with a browser.
These results cover unavailable checks only. The first and last list pages
include administrative commands alongside site adapters.
