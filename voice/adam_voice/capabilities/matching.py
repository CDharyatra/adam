"""Which saved item was meant. Not an app: it offers no capabilities."""

from __future__ import annotations

import re
from collections.abc import Callable

_FILLER = {"the", "a", "an", "my", "to", "for", "about", "of", "is", "reminder", "timer", "note",
           "alarm", "project"}


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - _FILLER


def matching(items: list, about: str, text_of: Callable) -> list:
    """The items sharing the most words with what was asked for."""
    if not words(about):
        return items
    scores = [len(words(about) & words(text_of(item))) for item in items]
    best = max(scores, default=0)
    return [item for item, score in zip(items, scores) if best and score == best]


def capabilities(context) -> list:
    return []
