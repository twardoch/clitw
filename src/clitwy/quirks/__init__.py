# this_file: src/clitwy/quirks/__init__.py
"""Provider-specific exceptions indexed by current and historical launcher ids."""

from . import docusign, higgsfield, lmnt

RETIREMENTS = dict.fromkeys(lmnt.LMNT_NAMES, lmnt)
REF_RESOLVERS = dict.fromkeys(docusign.PROVIDERS, docusign.resolve_shared)
STREAM_LIMITS = dict.fromkeys(higgsfield.PROVIDERS, (higgsfield.HIGGSFIELD_URL, higgsfield.HIGGSFIELD_EVENT_BYTES))
