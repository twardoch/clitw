# this_file: src/clitwy/health_legacy.py
"""Keep 2.x imports pointing at the moved module."""

import sys

from clitwy.migrate import legacy

sys.modules[__name__] = legacy
