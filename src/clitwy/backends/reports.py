# this_file: src/clitwy/backends/reports.py
"""Run installed-provider probes and stream private JSONL reports."""

import json
import os
import stat
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import nullcontext
from pathlib import Path


def report(names: Iterable[str], probe: Callable[[str], dict], jobs: int, output: Path | None) -> Counter[str]:
    counts: Counter[str] = Counter()
    with (
        (
            open(output, "w", encoding="utf-8", opener=lambda p, f: os.open(p, f | getattr(os, "O_NOFOLLOW", 0), 0o600))
            if output
            else nullcontext(sys.stdout)
        ) as out,
        ThreadPoolExecutor(max_workers=jobs) as pool,
    ):
        if output and os.name == "posix" and stat.S_ISREG(os.fstat(out.fileno()).st_mode):
            os.fchmod(out.fileno(), 0o600)
        for future in as_completed([pool.submit(probe, name) for name in names]):
            row = future.result()
            counts[row["status"]] += 1
            if row.get("reason") == "authentication_required":
                counts["auth_required"] += 1
            print(json.dumps(row), file=out, flush=True)
    return counts
