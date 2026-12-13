# this_file: src/clitwy/runtimes/__init__.py
"""Local prerequisite detection. Discovery never installs a runtime."""

import shutil

from clitwy.core import procs
from clitwy.core.errors import ClitwyError


def probe(binary: str, *args: str) -> str | None:
    """Return one line from a successful probe, including stderr-only versions."""
    path = shutil.which(binary)
    if not path:
        return None
    try:
        result = procs.run([path, *args], timeout=5)
    except (OSError, ClitwyError, TimeoutError):
        return None
    output = result.stdout.strip() or result.stderr.strip()
    return output.splitlines()[0] if output else None
