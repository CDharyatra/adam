"""The talking loop: who has the floor, and what counts as an interruption."""

from __future__ import annotations

import re
from collections import deque

import numpy as np

from .listen import Final
from .tools import is_no, is_yes
from .turns import FRAME_S

TAIL_FRAMES = 10                        # half-duplex: ignore 0.3 s after playback
GRACE_FRAMES = round(0.5 / FRAME_S)     # playback cannot be interrupted while AEC settles
MAX_PAUSE_FRAMES = round(1.5 / FRAME_S)  # speech with no words for this long is noise
REPLAY_FRAMES = round(1.5 / FRAME_S)     # audio replayed on waking, for one-breath requests
FOLLOW_UP_FRAMES = round(8 / FRAME_S)    # quiet this long puts Adam back to sleep
WAKE_PHRASE = re.compile(r"^\W*(?:(?:hey|hay|hi|okay|ok|so)\b\W*){0,3}(?:(?:adam|atom|adams)\b\W*)?",
                         re.IGNORECASE)
BACKCHANNEL = {"mm", "mhm", "mmhmm", "hmm", "uh", "um", "ah", "oh",
               "yeah", "yes", "okay", "ok", "right", "sure"}
STOP = {"stop", "wait", "quiet", "enough", "shut"}
AROUND_STOP = {"no", "please", "adam", "it", "talking", "okay", "now", "up",
               "i", "want", "you", "to", "told", "can"}


def words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", text.lower()))


def strip_wake(text: str) -> str:
    """The request without the "Hey Adam" in front of it."""
    match = WAKE_PHRASE.match(text)
    said = words(match.group())
    if "adam" in said or "atom" in said or not words(text[match.end():]):
        return text[match.end():]
    return text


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
             spotter=None, wake=None, on_wake=lambda: None, on_sleep=lambda: None,
             alerts=None, end_when_quiet=False, on_stop=lambda: None,
             muted=lambda: False) -> None:
    """recheck: transcript of the latest raw audio. key_pressed: the stop key.
    note: called with what was picked up while speaking (--debug).
    spotter: hears "stop" by itself; only safe when the microphone hears no echo.
    wake: hears \"Hey Adam\"; without it Adam is always listening.
    alerts: returns what has come due (timers) and must be announced.
    end_when_quiet: return (after on_sleep) instead of waiting on: a phone conversation.
    on_stop: the user said "stop". muted: another device has the conversation."""
    speaking = paused = False
    playing = held = 0
    tail = TAIL_FRAMES
    asked_at = 0.0
    asleep = wake is not None
    woken_by_voice = False  # the wake phrase is still in front of the next request
    quiet = 0
    recent: deque = deque(maxlen=REPLAY_FRAMES)
    heard_frames, loudest = 0, 0.0
    stopped = False  # the turn in progress is the "stop" already acted on
    ended = False    # "stop" ends a conversation that does not wait on

    def answer(event: Final) -> None:
        nonlocal speaking, playing, tail, asked_at, stopped, woken_by_voice, ended
        text = event.text
        if woken_by_voice:
            text = strip_wake(text)
            if not words(text):
                return  # only the wake phrase; the request comes next
            woken_by_voice = False
        misheard, stopped = stopped and len(words(text).split()) <= 2, False
        if misheard or is_stop(text):
            responder.unanswered = None
            responder.drop_pending()
            if end_when_quiet:
                ended = True
                on_stop()
            return
        asked_at = listener.last_speech
        responder.respond(text)
        speaking, playing, tail = True, 0, TAIL_FRAMES
        if spotter:
            spotter.reset()

    def silence() -> None:
        nonlocal speaking, paused
        responder.cancel()  # flushes playback, so any pause is over too
        responder.unanswered = None
        responder.drop_pending()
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

    def hear(frame) -> None:
        """A frame while Adam is not speaking."""
        nonlocal stopped
        listener.barging = False
        if event := listener.feed(frame):
            on_event(event)
            if isinstance(event, Final):
                answer(event)
        elif not listener.active:
            stopped = False

    for frame in frames:
        if ended:
            return
        if muted():
            if speaking:
                silence()
            listener.reset()
            if wake and not asleep:
                asleep = True
                wake.reset()
            continue
        pressed = key_pressed()
        if alerts and not speaking and not listener.active and (due := alerts()):
            responder.announce(" ".join(due))
            speaking, playing, tail = True, 0, TAIL_FRAMES
            if asleep:  # stay awake, so "stop" works
                asleep, quiet = False, 0
                listener.reset()
            if spotter:
                spotter.reset()
            continue
        if asleep:
            recent.append(frame)
            woken = wake.feed(frame)
            if not (woken or pressed):
                continue
            asleep, woken_by_voice, quiet = False, not pressed, 0
            listener.reset()
            on_wake()
            if pressed:
                hear(frame)
            else:
                for earlier in recent:
                    hear(earlier)
            continue
        if (wake or end_when_quiet) and not speaking and not listener.active and not pressed:
            quiet += 1
            if quiet > FOLLOW_UP_FRAMES:
                if end_when_quiet:
                    on_sleep()
                    return
                asleep = True
                wake.reset()
                recent.clear()
                on_sleep()
                continue
        else:
            quiet = 0
        if pressed and speaking:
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
            hear(frame)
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
        answering = event and responder.awaiting and (is_yes(event.text) or is_no(event.text))
        if event and (answering or interrupts(event.text, player.started)):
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
