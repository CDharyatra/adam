"""`python -m adam_voice.listen`: live transcript with turn detection."""

from __future__ import annotations

import argparse
import time
from dataclasses import dataclass

import numpy as np

from .audio import read_wav
from .config import MissingModel, load_config
from .mic import MicError, Microphone, input_devices
from .setup import ROOT
from .turns import FRAME_S, End, Start, TurnDetector, TurnSettings


# a sentence does not end on one of these: the speaker has only paused
_DANGLING = {"a", "an", "the", "of", "to", "and", "or", "but", "for", "with", "from", "my",
             "because", "if", "than", "into", "about", "by"}
HOLD_FRAMES = round(2.0 / FRAME_S)  # how long to wait for the rest of such a sentence


@dataclass(frozen=True)
class Partial:
    text: str


@dataclass(frozen=True)
class Final:
    text: str
    reason: str


class Listener:
    """Frames in, transcript events out. Speech is decoded while it arrives."""

    def __init__(self, vad, detector: TurnDetector, stt):
        self._vad, self._detector, self._stt = vad, detector, stt
        self._active, self._shown = False, ""
        self._held, self._waited = "", 0  # the first part of a sentence broken by a pause
        self.last_speech = 0.0  # perf_counter time of the latest speech frame
        self.speech = 0.0  # speech probability of the latest frame

    @property
    def active(self) -> bool:
        """A turn is in progress."""
        return self._active or bool(self._held)

    @property
    def barging(self) -> bool:
        return self._detector.barging

    @barging.setter
    def barging(self, value: bool) -> None:
        self._detector.barging = value

    def no_echo(self) -> None:
        """Adam cannot hear itself (headset): interrupt as readily as when listening."""
        self._detector.echo = False

    def transcribe(self, audio: np.ndarray) -> str:
        """One-off transcript of a clip. Only between turns: it restarts the recogniser."""
        self._stt.start()
        self._stt.feed(audio)
        return self._stt.finish()

    def reset(self) -> None:
        self._held, self._waited = "", 0
        self._active = False
        self._detector.reset()
        self._vad.reset()

    def feed(self, frame: np.ndarray) -> Partial | Final | None:
        speech = self.speech = self._vad.feed(frame)
        if speech >= 0.5:
            self.last_speech = time.perf_counter()
        event = self._detector.feed(frame, speech)
        if isinstance(event, Start):
            self._active, self._shown = True, ""
            self._stt.start()
            return self._partial(self._stt.feed(event.audio))
        if not self._active:
            if self._held:
                self._waited += 1
                if self._waited >= HOLD_FRAMES:
                    held, self._held = self._held, ""
                    return Final(held, "timeout")
            return None
        text = self._stt.feed(frame)
        if isinstance(event, End):
            self._active = False
            self._vad.reset()
            final = f"{self._held} {self._stt.finish()}".strip()
            self._held, self._waited = "", 0
            last = final.lower().rstrip(" .,?!").rsplit(" ", 1)[-1]
            if last in _DANGLING and event.reason != "max":
                self._held = final
                return self._partial(final)
            return Final(final, event.reason) if final else None
        return self._partial(text)

    def _partial(self, text: str) -> Partial | None:
        text = f"{self._held} {text}".strip() if self._active else text.strip()
        if not text or text == self._shown:
            return None
        self._shown = text
        return Partial(text)


def build_listener(config, debug: bool = False) -> Listener:
    from .stages.stt import NemotronStt
    from .stages.turn import SmartTurn
    from .stages.vad import SileroVad

    stt_dir, vad, turn = config.require(
        config["stt"]["dir"], config["vad"]["model"], config["turn"]["model"])
    settings = TurnSettings(**config.sections.get("turns", {}))
    probability = SmartTurn(turn).probability

    def scored(audio):
        value = probability(audio)
        print(f"\n       (finished? {value:.2f}, needs more than {settings.complete})")
        return value

    return Listener(SileroVad(vad), TurnDetector(scored if debug else probability, settings),
                    NemotronStt(stt_dir, config["stt"]["threads"]))


def show(event) -> None:
    if isinstance(event, Partial):
        print(f"\r  ... {event.text[-100:]:<100}", end="", flush=True)
    elif isinstance(event, Final):
        print(f"\r  YOU: {event.text}  [{event.reason}]".ljust(108))


def wav_frames(path):
    audio = np.concatenate([read_wav(path), np.zeros(3 * 16000, np.float32)])
    for i in range(0, len(audio) - 511, 512):
        yield audio[i:i + 512]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wav", help="read this file instead of the microphone")
    parser.add_argument("--device", type=int, help="input device number (see --devices)")
    parser.add_argument("--devices", action="store_true", help="list input devices")
    parser.add_argument("--debug", action="store_true", help="show turn-model scores")
    args = parser.parse_args(argv)
    if args.devices:
        print("\n".join(input_devices()))
        return 0
    try:
        listener = build_listener(load_config(ROOT / "config.toml"), args.debug)
        if args.wav:
            for i, frame in enumerate(wav_frames(args.wav)):
                if event := listener.feed(frame):
                    show(event)
                    if isinstance(event, Final):
                        print(f"       (turn closed at {(i + 1) * FRAME_S:.2f} s of the file)")
            return 0
        with Microphone(args.device) as mic:
            print(f"Listening on: {mic.name}. Ctrl+C to stop. Nothing is saved.")
            dropped = 0
            for frame in mic:
                started = time.perf_counter()
                if event := listener.feed(frame):
                    show(event)
                    if isinstance(event, Final):
                        print(f"       (finishing took {(time.perf_counter() - started) * 1000:.0f} ms)")
                if mic.dropped > dropped:
                    dropped = mic.dropped
                    print(f"\n  warning: {dropped} audio blocks dropped (processing too slow)")
    except KeyboardInterrupt:
        print()
        return 0
    except (MicError, MissingModel) as e:
        print(e)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
