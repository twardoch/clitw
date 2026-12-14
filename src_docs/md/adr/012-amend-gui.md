---
this_file: src_docs/md/adr/012-amend-gui.md
---

# ADR-12. Serve the administration pages with Starlette

Use Starlette, uvicorn and Jinja for the [local interface](008-gui.md).
Serve pinned htmx and Alpine assets locally. The server owns validation
and authorization. Forms post to the same services used by the CLI.
Stream job events with an asynchronous response and the browser’s EventSource.

## What we measured

On macOS with Python 3.12, each candidate ran in a separate uv environment
with uvicorn 0.56.0, Jinja 3.1.6 and python-multipart 0.0.34. Timings
run from starting a fresh Python process to reading its first HTTP 200 on
an ephemeral loopback port. Each app rendered one minimal route. The
first run included Python bytecode generation.

| Candidate        | Three starts (ms) | Environment on disk | Wheel delta |
| ---------------- | ----------------- | ------------------- | ----------- |
| Starlette 1.10.0 | 396, 145, 125     | 3.4 MiB             | +58 B       |
| FastAPI 0.168.0  | 697, 277, 261     | 12 MiB              | +57 B       |
| NiceGUI 4.2.0    | 1562, 479, 960    | 58 MiB              | +56 B       |

Wheel measurements used the same archived source at commit 451bf33,
a fixed build timestamp and version, and a 281,196-byte baseline.
They measure only the optional dependency declarations. Static assets
and application code will add to that figure. Environment sizes include
dependencies shared with the CLI.

Starlette had the shortest starts. FastAPI offers typed routes and
[built-in SSE responses](https://fastapi.tiangolo.com/reference/sse/),
but the existing service contracts already validate inputs. NiceGUI
exceeded one second on its first start. A release-built SPA could ship
static files alongside the same server, but would require a separate
frontend build and more client state. We did not benchmark an SPA.

The runtime needs Python and a browser. Use platform-independent asyncio
and avoid POSIX-only signal handling. Windows and Linux startup and
the full dashboard still require separate acceptance runs.
