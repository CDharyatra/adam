"""Turns one user utterance into speech: the LLM and TTS run side by side."""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable
from datetime import datetime

from .splitter import ClauseSplitter

SYSTEM = (
    "You are Adam, a voice assistant running on the user's own laptop. Reply in one to three "
    "short spoken sentences, without lists or markdown. Answer questions, including how-to "
    "questions, directly from your knowledge and do not mention your limits. The one exception: "
    "you have no tools yet, so if the user tells you to operate the laptop (open an app, set a "
    "timer, send a message, play media), say you cannot do that yet and never claim it was done. "
    "The transcript may contain recognition mistakes."
)
FAILED = "Sorry, my language model is not responding."
_DONE = object()


class Responder:
    def __init__(self, llm_stream, synthesize, player, on_chunk: Callable[[str], None] = None,
                 keep_turns: int = 8):
        self._llm, self._tts, self._player = llm_stream, synthesize, player
        self._on_chunk = on_chunk or (lambda text: None)
        self._keep = keep_turns * 2
        self._generation = 0
        self._worker: threading.Thread | None = None
        self.history: list[dict] = []
        self.unanswered: str | None = None  # cut off before anything was said
        self.marks: dict[str, float] = {}  # perf_counter times for the last reply

    @property
    def busy(self) -> bool:
        return bool(self._worker and self._worker.is_alive()) or not self._player.idle

    def respond(self, text: str) -> None:
        self.cancel()
        self.wait()
        self._player.started.clear()
        if self.unanswered:
            text, self.unanswered = f"{self.unanswered} {text}", None
        self.marks = {"start": time.perf_counter()}
        self._worker = threading.Thread(target=self._run, args=(text, self._generation), daemon=True)
        self._worker.start()

    def cancel(self) -> None:
        """Stop at once. Anything still being produced for this reply is stale."""
        self._generation += 1
        self._player.flush()

    def wait(self) -> None:
        if self._worker:
            self._worker.join()

    def _mark(self, name: str) -> None:
        self.marks.setdefault(name, time.perf_counter())

    def _produce(self, messages, generation, chunks: queue.Queue, errors: list) -> None:
        splitter = ClauseSplitter()
        try:
            for delta in self._llm(messages):
                if generation != self._generation:
                    return
                self._mark("first_token")
                for chunk in splitter.feed(delta):
                    chunks.put(chunk)
            for chunk in splitter.flush():
                chunks.put(chunk)
        except Exception as e:  # the server can fail in many ways; tell the user
            errors.append(e)
        finally:
            chunks.put(_DONE)

    def _run(self, text: str, generation: int) -> None:
        local = datetime.now().astimezone()
        offset = local.strftime("%z")
        now = (f"{local:%A %d %B %Y, %H:%M}, local time on this laptop "
               f"({local.tzname()}, UTC{offset[:3]}:{offset[3:]})")
        messages = [{"role": "system", "content": f"{SYSTEM} It is now {now}."},
                    *self.history, {"role": "user", "content": text}]
        chunks, errors = queue.Queue(), []
        threading.Thread(target=self._produce, args=(messages, generation, chunks, errors),
                         daemon=True).start()
        while (chunk := chunks.get()) is not _DONE and generation == self._generation:
            self._say(chunk, generation)
        if errors:
            print(f"\n  language model error: {errors[0]}")
            self._say(FAILED, generation)
        while not self._player.idle and generation == self._generation:
            time.sleep(0.02)
        heard = " ".join(t for t in self._player.started if t != FAILED)
        if heard:  # keep only what was actually played
            self.history += [{"role": "user", "content": text},
                             {"role": "assistant", "content": heard}]
            del self.history[:-self._keep]
        elif generation != self._generation:
            self.unanswered = text

    def _say(self, chunk: str, generation: int) -> None:
        try:
            samples, _ = self._tts(chunk)
        except Exception as e:
            print(f"\n  speech output error: {e}")
            return
        if generation != self._generation:
            return
        self._mark("first_audio")
        self._player.play(samples, chunk)
        self._on_chunk(chunk)
