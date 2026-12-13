---
this_file: src_docs/md/adr/004-services.md
---

# ADR-4. Shared Python services

**Target for clitwy 3.** The CLI, Python API, web interface and agent
configuration writers call plain functions in `clitwy.services` that return
typed results. Callers can reuse installation and authentication logic
without starting a second clitwy process or parsing terminal output.

Long operations such as bulk authentication checks return a `Job` that
streams log events. The CLI renders those events with Rich. The
[web interface](008-gui.md) delivers the same events over server-sent
events (SSE).
