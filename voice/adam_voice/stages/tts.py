"""Kokoro text to speech. Its phonemizer (espeak-ng) is GPL-3.0; see docs/design.md."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from kokoro_onnx import Kokoro


class Remembered:
    """Keeps what was already synthesized: short replies repeat, and each costs most of a second."""

    def __init__(self, synthesize, limit: int = 200):
        self._synthesize, self._limit, self._kept = synthesize, limit, {}

    def __call__(self, text: str):
        if (made := self._kept.get(text)) is None:
            made = self._kept[text] = self._synthesize(text)
            if len(self._kept) > self._limit:
                del self._kept[next(iter(self._kept))]
        return made


class KokoroTts:
    def __init__(self, model: Path, voices: Path, voice: str):
        self._kokoro = Kokoro(str(model), str(voices))
        self._voice = voice
        self.synthesize = Remembered(self._create)

    def _create(self, text: str) -> tuple[np.ndarray, int]:
        samples, rate = self._kokoro.create(text, voice=self._voice, lang="en-us")
        return samples.astype(np.float32), rate
