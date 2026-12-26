"""Cuts a streaming reply into speakable chunks, the first one early."""

from __future__ import annotations

import re
import unicodedata

_ABBREVIATIONS = {"mr", "mrs", "ms", "dr", "prof", "st", "vs", "etc", "e.g", "i.e"}

# Words a chunk should not end on when it has to be cut without punctuation.
_LINKING = {"a", "an", "the", "of", "to", "in", "on", "at", "for", "with", "and", "or", "but",
            "because", "that", "which", "is", "are", "was", "its", "your", "my", "as", "by"}


def clean(text: str) -> str:
    """Drop markdown marks and symbols a voice should not read."""
    text = re.sub(r"(?m)^\s*(?:[-*+]|#+)\s+", "", text)
    text = "".join(c for c in text if c not in "*_`#>~|" and unicodedata.category(c) != "So"
                   and c not in "\ufe0f\u200d")
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r" ([,.!?;:])", r"\1", text)
    return text if any(c.isalnum() for c in text) else ""


class ClauseSplitter:
    def __init__(self, first_max: int = 30, second_max: int = 70,
                 later_max: int = 160):
        self._limits = (first_max, second_max, later_max)
        self._text, self._count = "", 0

    def feed(self, delta: str) -> list[str]:
        self._text += delta
        chunks = []
        while (cut := self._cut()) is not None:
            chunk, self._text = clean(self._text[:cut]), self._text[cut:].lstrip()
            if chunk:
                chunks.append(chunk)
                self._count += 1
        return chunks

    def flush(self) -> list[str]:
        chunk, self._text = clean(self._text), ""
        return [chunk] if chunk else []

    def _cut(self) -> int | None:
        """Where the next chunk ends, or None to wait for more text."""
        marks = ".!?,;:" if self._count == 0 else ".!?"
        limit = self._limits[min(self._count, 2)]
        for i, char in enumerate(self._text):
            if i >= limit:
                break
            if char == "\n" and self._text[:i].strip():
                return i + 1
            # A mark ends a chunk only when a space follows, so 3.14 stays whole.
            if char in marks and self._text[i + 1:i + 2].isspace():
                words = self._text[:i].split()
                last = words[-1].lower().strip("(\"'") if words else ""
                if not (char == "." and (last in _ABBREVIATIONS or len(last) == 1)):
                    return i + 1
        if len(self._text) <= limit:
            return None
        head = self._text[:limit]
        marks = [m.end() for m in re.finditer(r"[,;:](?=\s)", self._text[:limit + 1])]
        if marks:  # only marks followed by a space: not the one in 3:13 or 1,000
            return marks[-1]
        words = head[:head.rfind(" ") + 1].split()
        while len(words) > 1 and words[-1].lower() in _LINKING:
            words.pop()
        if not words:
            return None
        end = 0
        for word in words:
            end = self._text.index(word, end) + len(word)
        return end
