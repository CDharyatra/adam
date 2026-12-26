"""Microphone capture. The audio callback only copies; work happens in the caller."""

from __future__ import annotations

import queue
from collections.abc import Iterable, Iterator

import numpy as np
import sounddevice as sd

FRAME = 512


class MicError(Exception):
    pass


def frames_from(blocks: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
    pending = np.zeros(0, np.float32)
    for block in blocks:
        pending = np.concatenate([pending, block])
        while len(pending) >= FRAME:
            yield pending[:FRAME]
            pending = pending[FRAME:]


def _wasapi() -> dict | None:
    return next((a for a in sd.query_hostapis() if a["name"] == "Windows WASAPI"), None)


def input_devices() -> list[str]:
    api = _wasapi()
    indices = api["devices"] if api else range(len(sd.query_devices()))
    return [f"{i}: {d['name']}" for i in indices
            if (d := sd.query_devices(i))["max_input_channels"] > 0]


class Microphone:
    def __init__(self, device: int | None = None, max_blocks: int = 300):
        self._device = device
        self._queue: queue.Queue[np.ndarray] = queue.Queue(max_blocks)
        self.dropped = 0
        self.name = ""

    def _callback(self, indata, _frames, _time, status) -> None:
        if status.input_overflow:
            self.dropped += 1
        try:
            self._queue.put_nowait(indata[:, 0].copy())
        except queue.Full:
            self.dropped += 1

    def __enter__(self) -> "Microphone":
        try:
            api = _wasapi()
            device = self._device
            if device is None and api:
                device = api["default_input_device"]
            info = sd.query_devices(device, "input")
            extra = None
            if api and sd.query_hostapis(info["hostapi"])["name"] == "Windows WASAPI":
                extra = sd.WasapiSettings(auto_convert=True)  # let Windows resample to 16 kHz
            self._stream = sd.InputStream(
                samplerate=16000, channels=1, dtype="float32", blocksize=FRAME,
                device=device, callback=self._callback, extra_settings=extra)
            self._stream.start()
        except (sd.PortAudioError, ValueError) as e:
            raise MicError(f"Could not open the microphone: {e}. "
                           "See --devices and Windows microphone privacy settings.") from e
        self.name = info["name"]
        return self

    def __exit__(self, *exc) -> None:
        self._stream.stop()
        self._stream.close()

    def __iter__(self) -> Iterator[np.ndarray]:
        def blocks():
            while True:
                try:
                    yield self._queue.get(timeout=3)
                except queue.Empty:
                    raise MicError("The microphone stopped sending audio.") from None
        return frames_from(blocks())
