# this_file: src/clitwy/runtimes/node.py
"""Node toolchain requirements for OpenCLI and thenavidm."""

import re
from typing import Literal

from clitwy.core.errors import PrereqMissing
from clitwy.core.models import Requirement, RuntimeReport

from . import probe

Backend = Literal["opencli", "navidm"]
MINIMUM = {"opencli": (20, 18, 1), "navidm": (22, 0, 0)}


def detect(backend: Backend) -> RuntimeReport:
    minimum = MINIMUM[backend]
    versions = {name: probe(name, "--version") for name in ("node", "npm", "npx")}
    required = ("npm",) if backend == "opencli" else ("npm", "npx")
    missing = [Requirement(kind="runtime", name=name) for name in required if not versions[name]]
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", versions["node"] or "")
    if not match or tuple(map(int, match.groups())) < minimum:
        missing.insert(0, Requirement(kind="runtime", name="node", version=">=" + ".".join(map(str, minimum))))
    return RuntimeReport(
        available=not missing, missing=missing, details={**versions, "prefix": probe("npm", "prefix", "-g")}
    )


def require(backend: Backend) -> RuntimeReport:
    report = detect(backend)
    if report.missing:
        raise PrereqMissing(", ".join(r.name + (r.version or "") for r in report.missing))
    return report
