# this_file: src/clitwy/quirks/lmnt.py
"""Identify only the original LMNT stock snapshots during name migration."""

from pathlib import Path

# LMNT announced its shutdown at https://www.lmnt.com/. Both stock names used this exact snapshot.
LMNT_NAMES = {"mcx-lmnt", "mcx-lmnt-apik"}
LMNT_SNAPSHOT = "0bf07de5e45cda86364d086ae7366342bc165fe6f03895d5095fe1c450ba47dc"

SIGNATURE = ("https://api.lmnt.com", "x-api-key:env:LMNT_API_KEY")
LABEL = "LMNT"


def matches(entry: dict) -> bool:
    return (
        Path(entry.get("source", "")).name == LMNT_SNAPSHOT + ".json"
        and entry.get("description") == "LMNT — low-latency speech synthesis"
    )
