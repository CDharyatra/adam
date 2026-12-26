"""Speaker output as a queue of chunks that can be dropped at any moment."""

from __future__ import annotations

import threading
from collections import deque

import numpy as np

RATE = 24000  # Kokoro's output rate


class Player:
    def __init__(self):
        self._lock = threading.Lock()
        self._chunks: deque[list] = deque()  # [samples, position, text]
        self.started: list[str] = []         # texts that reached the speaker
        self.tap = None                      # given every block as it is played
        self._paused = False

    def play(self, samples: np.ndarray, text: str) -> None:
        with self._lock:
            self._chunks.append([samples, 0, text])

    def flush(self) -> None:
        with self._lock:
            self._chunks.clear()
            self._paused = False

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    @property
    def idle(self) -> bool:
        return not self._chunks

    def fill(self, out: np.ndarray) -> None:
        """Called by the audio device for the next block."""
        out[:] = 0
        n = 0
        with self._lock:
            while n < len(out) and self._chunks and not self._paused:
                chunk = self._chunks[0]
                samples, position, text = chunk
                if position == 0:
                    self.started.append(text)
                take = min(len(out) - n, len(samples) - position)
                out[n:n + take] = samples[position:position + take]
                n += take
                chunk[1] += take
                if chunk[1] >= len(samples):
                    self._chunks.popleft()
        if self.tap:
            self.tap(out)


class Speaker(Player):
    """A Player connected to the default output device."""

    def __enter__(self) -> "Speaker":
        import sounddevice as sd

        api = next((a for a in sd.query_hostapis() if a["name"] == "Windows WASAPI"), None)
        device = api["default_output_device"] if api else None
        self.name = sd.query_devices(device, "output")["name"]
        self._stream = sd.OutputStream(
            samplerate=RATE, channels=1, dtype="float32", latency="low",
            device=device,
            extra_settings=sd.WasapiSettings(auto_convert=True) if api else None,
            callback=lambda out, *_: self.fill(out[:, 0]))
        self._stream.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stream.stop()
        self._stream.close()


class SilentPlayer(Player):
    """For --mute and tests: discards audio at once."""

    def play(self, samples: np.ndarray, text: str) -> None:
        super().play(samples, text)
        self.fill(np.zeros(len(samples), np.float32))

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        pass
