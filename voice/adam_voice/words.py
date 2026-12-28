"""What people put in front of a request: "Okay, so uh, Adam, can you..."."""

from __future__ import annotations

import re

_FILLER = re.compile(r"^(?:(?:hey|hi|ok|okay|so|uh|um|and|no|adam)\b[,.!]?\s+)+", re.IGNORECASE)


def bare(said: str) -> str:
    return _FILLER.sub("", said.strip().replace("\u2019", "'"))
