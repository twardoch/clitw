# this_file: src/clitwy/health_probes.py
"""Keep 2.x imports and probe overrides pointing at the same module."""

import sys

from .health import probes

sys.modules[__name__] = probes
