"""Removes Adam's own voice from the microphone (WebRTC AEC3)."""

from __future__ import annotations

import threading

import numpy as np
from pywebrtc_audio import EchoCanceller as Aec3

BLOCK = 160              # WebRTC works in 10 ms blocks at 16 kHz
MAX_REFERENCE = 8000     # 0.5 s: older playback is dropped so the two streams cannot drift
STEP = 24000 / 16000
ON_THE_EARS = ("headset", "headphone", "earphone", "earbud", "airpods", "buds")


def needs_echo_cancel(mode: str, output_name: str) -> bool:
    """With no echo to find, the canceller mutes the user instead, so headsets skip it."""
    if mode == "auto":
        return not any(word in output_name.lower() for word in ON_THE_EARS)
    return mode == "on"


class EchoCanceller:
    def __init__(self, delay_ms: int = 40):
        self._aec = Aec3(sample_rate=16000, num_channels=1, stream_delay_ms=delay_ms)
        self._lock = threading.Lock()  # reference() runs on the playback thread
        self._far = np.zeros(0, np.float32)
        self._source = np.zeros(0, np.float32)  # 24 kHz samples not yet resampled
        self._position = 0.0
        self._near = np.zeros(0, np.float32)
        self._out = np.zeros(BLOCK, np.float32)  # 10 ms head start so frames stay whole

    @property
    def buffered(self) -> int:
        return len(self._far)

    def reference(self, played: np.ndarray) -> None:
        """What the speaker is playing now, at 24 kHz, silence included."""
        source = np.concatenate([self._source, played])
        at = np.arange(self._position, len(source) - 1, STEP)
        resampled = np.interp(at, np.arange(len(source)), source).astype(np.float32)
        following = at[-1] + STEP if len(at) else self._position
        used = min(int(following), len(source))
        self._source, self._position = source[used:], following - used
        with self._lock:
            self._far = np.concatenate([self._far, resampled])[-MAX_REFERENCE:]

    def clean(self, frame: np.ndarray) -> np.ndarray:
        self._near = np.concatenate([self._near, frame])
        while len(self._near) >= BLOCK:
            near, self._near = self._near[:BLOCK], self._near[BLOCK:]
            with self._lock:
                far, self._far = self._far[:BLOCK], self._far[BLOCK:]
            far = np.pad(far, (0, BLOCK - len(far)))
            self._out = np.concatenate([self._out, self._aec.process(near, far)])
        out, self._out = self._out[:len(frame)], self._out[len(frame):]
        return out
