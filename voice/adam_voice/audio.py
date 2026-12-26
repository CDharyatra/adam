"""Audio inside Adam is 16 kHz mono float32."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

RATE = 16000


def resample(audio: np.ndarray, rate: int, target: int = RATE) -> np.ndarray:
    if rate == target:
        return audio.astype(np.float32)
    n = round(len(audio) * target / rate)
    return np.interp(np.arange(n) * rate / target, np.arange(len(audio)), audio).astype(np.float32)


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError(f"{path}: only 16-bit WAV is supported")
        data = np.frombuffer(w.readframes(w.getnframes()), np.int16)
        mono = data.reshape(-1, w.getnchannels()).mean(axis=1) / 32768.0
        return resample(mono, w.getframerate())
