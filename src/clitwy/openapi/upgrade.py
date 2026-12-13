# this_file: src/clitwy/openapi/upgrade.py
"""Keep 2.x imports pointing at the moved module."""

import sys

from clitwy.migrate import upgrade

sys.modules[__name__] = upgrade
