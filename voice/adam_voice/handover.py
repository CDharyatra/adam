"""What the laptop's voice mode and the phone server share. Each is its own process."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path

CARRY_S = 30 * 60  # after this long, it is a new conversation
HELD_S = 5         # a holder that has not been heard from for this long has gone


def _write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(f".{os.getpid()}.tmp")
    draft.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    try:
        draft.replace(path)
    except OSError:  # the other process is reading it this instant; it will be written again
        draft.unlink(missing_ok=True)


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class SharedHistory:
    """The recent conversation, so it can be picked up on the other device."""

    def __init__(self, path: Path, now: Callable[[], float] = time.time):
        self._path, self._now = Path(path), now

    def load(self) -> list[dict]:
        saved = _read(self._path)
        if not saved or self._now() - saved["at"] > CARRY_S:
            return []
        return saved["history"]

    def save(self, history: list[dict]) -> None:
        _write(self._path, {"at": self._now(), "history": history})


class Floor:
    """Which device is being talked to. The others do not listen meanwhile."""

    def __init__(self, path: Path, now: Callable[[], float] = time.time):
        self._path, self._now = Path(path), now

    def take(self, device: str) -> None:
        """Call again every second or so while it lasts."""
        _write(self._path, {"device": device, "at": self._now()})

    def release(self, device: str) -> None:
        held = _read(self._path)
        if held and held["device"] == device:
            self._path.unlink(missing_ok=True)

    def held_by_other(self, device: str) -> bool:
        held = _read(self._path)
        return bool(held and held["device"] != device and self._now() - held["at"] < HELD_S)
