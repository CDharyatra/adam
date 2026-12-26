"""Kokoro text to speech. Its phonemizer (espeak-ng) is GPL-3.0; see docs/design.md."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from kokoro_onnx import Kokoro


class KokoroTts:
    def __init__(self, model: Path, voices: Path, voice: str):
        self._kokoro = Kokoro(str(model), str(voices))
        self._voice = voice

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        samples, rate = self._kokoro.create(text, voice=self._voice, lang="en-us")
        return samples.astype(np.float32), rate
