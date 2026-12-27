"""Decides when the user starts and finishes speaking."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

FRAME_S = 512 / 16000


@dataclass(frozen=True)
class TurnSettings:
    enter: float = 0.5        # VAD probability that counts as speech starting
    exit: float = 0.35        # and below which it counts as silence
    onset_frames: int = 3     # consecutive speech frames needed (about 100 ms)
    barge_onset_frames: int = 8  # more while Adam is speaking (about 250 ms)
    preroll_s: float = 0.32   # audio kept from before the onset
    pause_s: float = 0.2      # silence before asking the turn model
    recheck_s: float = 1.0    # and ask once more if it said unfinished
    complete: float = 0.5     # turn model probability that means "finished"
    timeout_s: float = 2.0    # silence that ends the turn regardless
    max_turn_s: float = 30.0


@dataclass(frozen=True, eq=False)
class Start:
    audio: np.ndarray  # pre-roll and onset


@dataclass(frozen=True)
class End:
    reason: str  # complete | timeout | max


class TurnDetector:
    def __init__(self, turn_probability: Callable[[np.ndarray], float], settings: TurnSettings):
        self._probability = turn_probability
        self._s = settings
        self._preroll: deque[np.ndarray] = deque(
            maxlen=round(settings.preroll_s / FRAME_S)
            + max(settings.onset_frames, settings.barge_onset_frames))
        self.barging = False
        self.echo = True  # Adam's voice may reach the microphone
        self.reset()

    def reset(self) -> None:
        self._preroll.clear()
        self._audio: list[np.ndarray] | None = None  # None: not in a turn
        self._onset = self._silent = 0
        self._asked = 0

    def feed(self, frame: np.ndarray, speech: float) -> Start | End | None:
        s = self._s
        if self._audio is None:
            self._preroll.append(frame)
            self._onset = self._onset + 1 if speech >= s.enter else 0
            needed = s.barge_onset_frames if self.barging and self.echo else s.onset_frames
            if self._onset < needed:
                return None
            self._audio = list(self._preroll)[-(round(s.preroll_s / FRAME_S) + needed):]
            return Start(np.concatenate(self._audio))

        self._audio.append(frame)
        if speech >= s.exit:
            self._silent, self._asked = 0, 0
        else:
            self._silent += 1
        if len(self._audio) * FRAME_S >= s.max_turn_s:
            return self._end("max")
        silence = self._silent * FRAME_S
        if silence >= s.timeout_s:
            return self._end("timeout")
        checks = (s.pause_s, s.recheck_s)  # each once per pause
        if self._asked < len(checks) and silence >= checks[self._asked]:
            self._asked += 1
            if self._probability(np.concatenate(self._audio)) > s.complete:
                return self._end("complete")
        return None

    def _end(self, reason: str) -> End:
        self.reset()
        return End(reason)
