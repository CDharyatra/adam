"""The talk key: a key combination read from any window (Windows)."""

from __future__ import annotations

import ctypes

_NAMES = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "space": 0x20}


def _is_down(code: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(code) & 0x8000)


class Hotkey:
    """pressed() is true once each time the whole combination goes down."""

    def __init__(self, combo: str, is_down=_is_down):
        parts = combo.lower().split("+")
        unknown = [p for p in parts if p not in _NAMES and len(p) != 1]
        if unknown:
            raise ValueError(f"unknown key in hotkey {combo!r}: {unknown[0]!r}")
        self._codes = [_NAMES.get(p) or ord(p.upper()) for p in parts]
        self._is_down, self._held = is_down, False

    def pressed(self) -> bool:
        down = all([self._is_down(code) for code in self._codes])
        first, self._held = down and not self._held, down
        return first
