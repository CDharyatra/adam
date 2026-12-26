"""The talking loop: who has the floor, and what counts as an interruption."""

from __future__ import annotations

import re

from .listen import Final
from .turns import FRAME_S

TAIL_FRAMES = 10                        # half-duplex: ignore 0.3 s after playback
GRACE_FRAMES = round(0.5 / FRAME_S)     # playback cannot be interrupted while AEC settles
MAX_PAUSE_FRAMES = round(1.5 / FRAME_S)  # speech with no words for this long is noise
BACKCHANNEL = {"mm", "mhm", "mmhmm", "hmm", "uh", "um", "ah", "oh",
               "yeah", "yes", "okay", "ok", "right", "sure"}
STOP = {"stop", "wait", "quiet", "enough", "stop it", "stop talking", "adam stop", "shut up"}


def words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", text.lower()))


def interrupts(heard: str, spoken: list[str]) -> bool:
    """True for words that are neither a backchannel nor Adam's own voice leaking back."""
    said = words(heard)
    if not said or set(said.split()) <= BACKCHANNEL:
        return False
    return f" {said} " not in f" {words(' '.join(spoken))} "


def converse(frames, listener, responder, player, on_event, on_reply_done, barge=True) -> None:
    speaking = paused = False
    playing = held = 0
    tail = TAIL_FRAMES

    def answer(event: Final) -> None:
        nonlocal speaking, playing, tail
        if words(event.text) in STOP:
            responder.unanswered = None
            return
        responder.respond(event.text)
        speaking, playing, tail = True, 0, TAIL_FRAMES

    for frame in frames:
        if speaking and not paused and not responder.busy and not (barge and listener.active):
            if not barge:
                tail -= 1
                if tail:
                    continue
                listener.reset()
            speaking = False
            on_reply_done()
            if not barge:
                continue
        if not speaking:
            listener.barging = False
            if event := listener.feed(frame):
                on_event(event)
                if isinstance(event, Final):
                    answer(event)
            continue
        if not barge:
            tail = TAIL_FRAMES
            continue

        listener.barging = True
        if player.started and playing < GRACE_FRAMES and not listener.active:
            playing += 1
            continue
        event = listener.feed(frame)
        if event and interrupts(event.text, player.started):
            responder.cancel()  # flushes playback, so the pause is over too
            speaking = paused = False
            on_event(event)
            if isinstance(event, Final):
                answer(event)
        elif listener.active:
            if not paused:
                player.pause()
                paused, held = True, 0
            held += 1
            if held >= MAX_PAUSE_FRAMES:
                listener.reset()
                player.resume()
                paused = False
        elif paused:
            player.resume()
            paused = False
