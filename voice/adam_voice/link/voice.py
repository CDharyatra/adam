"""A phone conversation: the same engine as the laptop's, with the phone as mic and speaker.

The phone sends 16 kHz PCM16 frames. It gets 24 kHz PCM16 chunks, each with a number, and says
when each one starts and finishes playing.
"""

from __future__ import annotations

import queue
import struct
import threading
import time
from collections.abc import Callable

import numpy as np

from ..conversation import converse
from ..listen import Final, Partial
from ..mic import frames_from

RATE = 24000
LOST_S = 5.0    # no audio from the phone for this long: the conversation is over
HEARD_S = 0.6   # this much speech that gave no words is worth saying "I didn't catch that"
MISSED = "I didn't catch that."


class RemotePlayer:
    """The Player the engine knows, playing on the phone."""

    def __init__(self, send: Callable, send_audio: Callable[[bytes], None],
                 now: Callable[[], float] = time.monotonic):
        self._send, self._send_audio, self._now = send, send_audio, now
        self._lock = threading.Lock()
        self._waiting: dict[int, tuple[str, float]] = {}  # number -> (text, seconds long)
        self._next = 0
        self._due = 0.0  # when everything sent should have finished, if the phone never says
        self.started: list[str] = []
        self.tap = None
        self.playing_at: float | None = None  # first sound of this reply, as the phone reports it

    def play(self, samples: np.ndarray, text: str) -> None:
        with self._lock:
            self._next += 1
            number, seconds = self._next, len(samples) / RATE
            self._waiting[number] = (text, seconds)
            self._due = max(self._due, self._now()) + seconds
        self._send("speak", id=number, text=text)
        pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
        self._send_audio(struct.pack("<I", number) + pcm.tobytes())

    def flush(self) -> None:
        with self._lock:
            self._waiting.clear()
            self._due = 0.0
        self._send("flush")

    def pause(self) -> None:
        self._send("pause")

    def resume(self) -> None:
        with self._lock:  # the pause put everything back
            self._due = self._now() + sum(s for _, s in self._waiting.values())
        self._send("resume")

    def reported(self, number: int, what: str) -> None:
        with self._lock:
            if number not in self._waiting:
                return  # already dropped
            if what == "started":
                self.playing_at = self.playing_at or time.perf_counter()
                self.started.append(self._waiting[number][0])
            elif what == "done":
                del self._waiting[number]

    @property
    def idle(self) -> bool:
        with self._lock:
            if self._waiting and self._now() > self._due + 3:
                self._waiting.clear()  # the phone never said; do not wait for ever
            return not self._waiting


class _Heard:
    """A Listener that notices speech which came to nothing."""

    def __init__(self, listener, missed: Callable[[], None]):
        self._listener, self._missed, self._frames = listener, missed, 0

    def __getattr__(self, name):
        return getattr(self._listener, name)

    @property
    def barging(self):
        return self._listener.barging

    @barging.setter
    def barging(self, value):
        self._listener.barging = value

    def feed(self, frame):
        was = self._listener.active
        event = self._listener.feed(frame)
        if self._listener.active:
            self._frames += self._listener.speech >= 0.5
        elif was:
            if event is None and not self.barging and self._frames * 0.032 >= HEARD_S:
                self._missed()
            self._frames = 0
        return event


class VoiceSession:
    """One tap of the phone's microphone button, until quiet, "stop" or a lost connection."""

    def __init__(self, talk, listener, synthesize, send: Callable, send_audio, floor=None,
                 timing: Callable[[dict], None] = None):
        self._talk, self._send, self._floor, self._timing = talk, send, floor, timing
        self.player = RemotePlayer(send, send_audio)
        self._blocks: queue.Queue = queue.Queue(500)
        self._stop = False
        self._reason = ""
        self._notices: list[str] = []
        self._listener = _Heard(listener, lambda: self._notices.append(MISSED))
        talk.use(self.player, synthesize, self._on_chunk)
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def join(self, timeout: float | None = None) -> None:
        self._thread.join(timeout)

    @property
    def over(self) -> bool:
        return bool(self._reason)

    # from the connection's thread

    def audio(self, data: bytes) -> None:
        try:
            self._blocks.put_nowait(np.frombuffer(data, "<i2").astype(np.float32) / 32768.0)
        except queue.Full:
            pass  # hopelessly behind; dropping is better than growing

    def played(self, number: int, what: str) -> None:
        self.player.reported(number, what)

    def stop(self, reason: str = "stopped") -> None:
        self._reason = self._reason or reason
        self._stop = True
        try:
            self._blocks.put_nowait(None)
        except queue.Full:
            pass

    # the conversation's own thread

    def _state(self, state: str, **more) -> None:
        self._send("voice", state=state, **more)

    def _on_chunk(self, text: str) -> None:
        self._state("speaking")

    def _incoming(self):
        taken = 0.0
        while not self._stop:
            try:
                block = self._blocks.get(timeout=LOST_S)
            except queue.Empty:
                self._reason = self._reason or "lost"
                return
            if block is None:
                return
            if self._floor and time.monotonic() - taken > 1:
                self._floor.take("phone")
                taken = time.monotonic()
            yield block

    def _on_event(self, event) -> None:
        if isinstance(event, (Partial, Final)):
            self._send("heard", text=event.text, final=isinstance(event, Final))
        if isinstance(event, Final):
            self._heard_at = time.perf_counter()
            self.player.playing_at = None
            self._state("thinking")

    def _done(self, asked_at: float) -> None:
        marks = self._talk.marks
        if self._timing and "first_audio" in marks and self.player.playing_at:
            def ms(a, b):
                return round((b - a) * 1000)
            self._timing({
                "end_of_speech_to_text_ms": ms(asked_at, marks["start"]),
                "text_to_reply_ms": ms(marks["start"], marks.get("first_token", marks["start"])),
                "reply_to_audio_ms": ms(marks.get("first_token", marks["start"]), marks["first_audio"]),
                "audio_to_phone_playing_ms": ms(marks["first_audio"], self.player.playing_at),
                "total_ms": ms(asked_at, self.player.playing_at)})
        self._state("listening")

    def _alerts(self) -> list[str]:
        notices, self._notices = self._notices[:1], []
        return notices

    def _run(self) -> None:
        try:
            self._listener.reset()
            self._state("listening")
            converse(frames_from(self._incoming()), self._listener, self._talk, self.player,
                     self._on_event, self._done, end_when_quiet=True,
                     on_sleep=lambda: self.stop("quiet"), on_stop=lambda: self.stop("stopped"),
                     alerts=self._alerts)
        except Exception as e:  # never fail silently
            print(f"\n  voice conversation failed: {e}")
            self._reason = self._reason or "error"
        finally:
            self._talk.cancel()
            self._talk.drop_pending()
            if self._floor:
                self._floor.release("phone")
            self._reason = self._reason or "stopped"
            self._state("ended", reason=self._reason)
