"""The talking loop: who has the floor, and what counts as an interruption."""

from __future__ import annotations

import re

import numpy as np

from .listen import Final
from .turns import FRAME_S

TAIL_FRAMES = 10                        # half-duplex: ignore 0.3 s after playback
GRACE_FRAMES = round(0.5 / FRAME_S)     # playback cannot be interrupted while AEC settles
MAX_PAUSE_FRAMES = round(1.5 / FRAME_S)  # speech with no words for this long is noise
BACKCHANNEL = {"mm", "mhm", "mmhmm", "hmm", "uh", "um", "ah", "oh",
               "yeah", "yes", "okay", "ok", "right", "sure"}
STOP = {"stop", "wait", "quiet", "enough", "shut"}
AROUND_STOP = {"no", "please", "adam", "it", "talking", "okay", "now", "up",
               "i", "want", "you", "to", "told", "can"}


def words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", text.lower()))


def interrupts(heard: str, spoken: list[str]) -> bool:
    """True for words that are neither a backchannel nor Adam's own voice leaking back."""
    said = words(heard)
    if not said or set(said.split()) <= BACKCHANNEL:
        return False
    return f" {said} " not in f" {words(' '.join(spoken))} "


def is_stop(heard: str) -> bool:
    """"Stop", "no stop", "Adam stop please": end the reply and say nothing more."""
    said = set(words(heard).split())
    return bool(said & STOP) and said <= STOP | AROUND_STOP


def converse(frames, listener, responder, player, on_event, on_reply_done, barge=True,
             recheck=lambda: "", key_pressed=lambda: False, note=None,
             spotter=None) -> None:
    """recheck: transcript of the latest raw audio. key_pressed: the stop key.
    note: called with what was picked up while speaking (--debug).
    spotter: hears "stop" by itself; only safe when the microphone hears no echo."""
    speaking = paused = False
    playing = held = 0
    tail = TAIL_FRAMES
    asked_at = 0.0
    heard_frames, loudest = 0, 0.0
    stopped = False  # the turn in progress is the "stop" already acted on

    def answer(event: Final) -> None:
        nonlocal speaking, playing, tail, asked_at, stopped
        misheard, stopped = stopped and len(words(event.text).split()) <= 2, False
        if misheard or is_stop(event.text):
            responder.unanswered = None
            return
        asked_at = listener.last_speech
        responder.respond(event.text)
        speaking, playing, tail = True, 0, TAIL_FRAMES
        if spotter:
            spotter.reset()

    def silence() -> None:
        nonlocal speaking, paused
        responder.cancel()  # flushes playback, so any pause is over too
        responder.unanswered = None
        speaking = paused = False

    def measure(frame) -> None:
        nonlocal heard_frames, loudest
        if listener.speech >= 0.5:
            heard_frames += 1
            loudest = max(loudest, float(np.abs(frame).max()))
        elif heard_frames:
            note(f"speech {heard_frames * FRAME_S * 1000:.0f} ms, loudness {loudest:.2f}")
            heard_frames, loudest = 0, 0.0

    def missed_stop() -> bool:
        heard = recheck()
        if note:
            note(f"no words yet; second look heard {words(heard) or 'nothing'}")
        said = set(words(heard).split())
        return bool(said & STOP - set(words(" ".join(player.started)).split()))

    for frame in frames:
        if key_pressed() and speaking:
            silence()
            listener.reset()
            continue
        if (spotter and speaking and barge and spotter.feed(frame)
                and "stop" not in words(" ".join(player.started)).split()):
            if note:
                note("heard the stop word")
            silence()
            stopped = True
        if speaking and not paused and not responder.busy and not (barge and listener.active):
            if not barge:
                tail -= 1
                if tail:
                    continue
                listener.reset()
            speaking = False
            on_reply_done(asked_at)
            if not barge:
                continue
        if not speaking:
            listener.barging = False
            if event := listener.feed(frame):
                on_event(event)
                if isinstance(event, Final):
                    answer(event)
            elif not listener.active:
                stopped = False
            continue
        if not barge:
            tail = TAIL_FRAMES
            continue

        listener.barging = True
        if player.started and playing < GRACE_FRAMES and not listener.active:
            playing += 1
            continue
        event = listener.feed(frame)
        if note:
            measure(frame)
            if event:
                note(f"words: {event.text}")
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
                if note:
                    note("paused to listen")
            held += 1
            if held >= MAX_PAUSE_FRAMES:
                listener.reset()
                if missed_stop():
                    silence()
                else:
                    player.resume()
                    paused = False
        elif paused:
            if not event and missed_stop():
                silence()
            else:
                player.resume()
                paused = False
