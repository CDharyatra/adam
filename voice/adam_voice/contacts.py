"""The phone's contact names and numbers, kept encrypted on this laptop.

Each phone sends its whole list; it replaces that phone's last one, so edits and deletions
follow. Nothing here is ever logged."""

from __future__ import annotations

import re
import threading
from pathlib import Path

from . import secure

MOST = 5000
_SPELLINGS = (("sh", "s"), ("ph", "f"), ("th", "t"), ("dh", "d"), ("bh", "b"), ("kh", "k"),
              ("gh", "g"), ("ck", "k"), ("q", "k"), ("w", "v"), ("z", "j"), ("y", "i"),
              ("ee", "i"), ("ie", "i"), ("ei", "i"), ("oo", "u"), ("ou", "u"))


def sound(word: str) -> str:
    """One key for spellings that are said alike: Deepika, Dipika and Dipeeka."""
    word = word.lower()
    for written, said in _SPELLINGS:
        word = word.replace(written, said)
    word = re.sub(r"(.)\1+", r"\1", word)
    return word[:-1] if len(word) > 2 and word.endswith("h") else word


def _words(text: str) -> list[str]:
    return [w for w in re.split(r"[\W_]+", text.lower()) if w]


class Contacts:
    def __init__(self, path: Path | None):
        self._path, self._lock, self._memory = path, threading.Lock(), {}

    def _load(self) -> dict:
        data = secure.read(self._path) if self._path else self._memory
        return data or {}

    def _save(self, data: dict) -> None:
        if not self._path:
            self._memory = data
        elif data:
            secure.write(self._path, data)
        else:
            self._path.unlink(missing_ok=True)

    def update(self, device: str, people: list) -> None:
        with self._lock:
            data = self._load()
            if data.get("off"):
                return
            kept = [[str(p.get("name", ""))[:100], str(p.get("number", ""))[:30]]
                    for p in people[:MOST] if isinstance(p, dict) and p.get("name")]
            phones = data.setdefault("phones", {})
            if kept:
                phones[device] = kept
            else:
                phones.pop(device, None)
            if not phones:
                data.pop("phones")
            self._save(data)

    def drop(self, device: str) -> None:
        """The phone was unpaired."""
        with self._lock:
            data = self._load()
            data.get("phones", {}).pop(device, None)
            if not data.get("phones"):
                data.pop("phones", None)
                data.pop("chosen", None)
            self._save(data)

    def forget(self) -> None:
        with self._lock:
            self._save({"off": True})

    def share_again(self) -> None:
        with self._lock:
            data = self._load()
            data.pop("off", None)
            self._save(data)

    def people(self) -> list[tuple[str, str]]:
        """(name, number) once per name."""
        found = {}
        for listed in self._load().get("phones", {}).values():
            for name, number in listed:
                if not found.get(name.lower(), ("", ""))[1]:
                    found[name.lower()] = (name, number)
        return list(found.values())

    def match(self, spoken: str) -> list[str]:
        """The names these words could mean, best kind of match only."""
        wanted = _words(spoken)
        if not wanted:
            return []
        names = [name for name, _ in self.people()]
        keys = [sound(w) for w in wanted]
        for same in (lambda words: words == wanted,
                     lambda words: set(wanted) <= set(words),
                     lambda words: [sound(w) for w in words] == keys,
                     lambda words: set(keys) <= {sound(w) for w in words}):
            if found := [n for n in names if same(_words(n))]:
                return found
        return []

    def number(self, name: str) -> str:
        """In international form, or nothing: a country code is never guessed here."""
        number = next((num for n, num in self.people() if n == name), "")
        return number if number.startswith("+") else ""

    def choose(self, spoken: str, name: str) -> None:
        """Remember who was meant by these words."""
        with self._lock:
            data = self._load()
            data.setdefault("chosen", {})[" ".join(map(sound, _words(spoken)))] = name
            self._save(data)

    def chosen(self, spoken: str) -> str | None:
        return self._load().get("chosen", {}).get(" ".join(map(sound, _words(spoken))))

    def resolve(self, spoken: str) -> list[str]:
        """match(), narrowed to the remembered choice when it is still one of them."""
        found = self.match(spoken)
        chosen = self.chosen(spoken)
        return [chosen] if chosen in found else found
