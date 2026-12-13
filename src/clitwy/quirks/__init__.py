# this_file: src/clitwy/quirks/__init__.py
"""Provider-specific exceptions indexed by current and historical launcher ids."""

from . import lmnt

RETIREMENTS = dict.fromkeys(lmnt.LMNT_NAMES, lmnt)
