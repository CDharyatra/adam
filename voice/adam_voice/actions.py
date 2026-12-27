"""What Adam can do. Each tool says itself what happened."""

from __future__ import annotations

import ctypes
import os
import re
from collections.abc import Callable
from datetime import datetime, timedelta

from .store import Store
from .tools import Confirm, Tool, Toolbox

# Windows virtual keys, and how often to press each
_KEYS = {"play": (0xB3, 1), "pause": (0xB3, 1), "play_pause": (0xB3, 1), "next": (0xB0, 1),
         "previous": (0xB1, 1), "volume_up": (0xAF, 5), "volume_down": (0xAE, 5), "mute": (0xAD, 1)}
_SAID = {"next": "Next.", "previous": "Previous.", "volume_up": "Volume up.",
         "volume_down": "Volume down.", "mute": "Toggled mute."}
_DURATION = re.compile(r"(timer|alarm|reminder|([\w-]+\s+){0,3}(hours?|minutes?|seconds?)(\s+timer)?)?",
                       re.IGNORECASE)
_FILLER = {"the", "a", "an", "my", "to", "for", "about", "of", "is", "reminder", "timer", "note",
           "alarm"}


_TIME_SAID = re.compile(
    r"\d|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|"
    r"forty|fifty|sixty|ninety|half|quarter|couple|few|noon|midnight|an hour|a minute|a second)\b",
    re.IGNORECASE)
_ALIASES = {"vs code": ("code",), "chrome": ("browser",), "file explorer": ("explorer", "files"),
            "calculator": ("calc",), "gmail": ("mail", "email"), "settings": ("setting",)}


def _timer_check(arguments: dict, said: str) -> str | None:
    return None if _TIME_SAID.search(said) else "For how long, or at what time?"


def _press(code: int) -> None:
    for flags in (0, 2):  # down, up
        ctypes.windll.user32.keybd_event(code, 0, flags, 0)


def _clock(t: datetime) -> str:
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - _FILLER


def _matching(items: list, about: str, text_of: Callable) -> list:
    """The items sharing the most words with what was asked for."""
    if not _words(about):
        return items
    scores = [len(_words(about) & _words(text_of(item))) for item in items]
    best = max(scores, default=0)
    return [item for item, score in zip(items, scores) if best and score == best]


def build_toolbox(store: Store, apps: dict[str, str], now=datetime.now,
                  start=os.startfile, press=_press) -> Toolbox:
    def set_timer(label: str = "", hours: int = 0, minutes: int = 0, seconds: int = 0,
                  at: str = "") -> str:
        label = "" if _DURATION.fullmatch(label.strip(" .")) else label.strip(" .")
        delay = timedelta(hours=hours, minutes=minutes, seconds=seconds)
        clock = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", at.strip())
        length = " ".join(f"{n} {unit}{'s' if n > 1 else ''}" for n, unit in
                          ((hours, "hour"), (minutes, "minute"), (seconds, "second")) if n)
        if clock:
            due = now().replace(hour=int(clock[1]), minute=int(clock[2]), second=0, microsecond=0)
            tomorrow = due <= now()
            due += timedelta(days=tomorrow)
            when = f"{'tomorrow ' if tomorrow else ''}at {_clock(due)}"
            name = f"{_clock(due)} alarm"
        elif delay:
            due, when = now() + delay, f"in {length}"
            name = f"{re.sub(r'(hour|minute|second)s', r'\1', length)} timer"
        else:
            return "For how long, or at what time?"
        store.add_timer(label or name, due, f"Reminder: {label}." if label else
                        f"Your {name} is up.")
        if label:
            return f"I'll remind you to {label} {when}."
        return f"Timer set for {length}." if not clock else f"Alarm set {when}."

    def list_timers() -> str:
        items = [f"{label} at {_clock(due)}" for _, label, due, _ in store.timers()]
        return f"You have: {'; '.join(items)}." if items else "You have no timers."

    def cancel_timer(label: str = "") -> str | Confirm:
        found = _matching(store.timers(), label, lambda t: t[1])
        if not found:
            return "I don't have a timer like that."
        if len(found) > 1:
            return f"Which one: {', or '.join(t[1] for t in found)}?"
        timer_id, name = found[0][0], found[0][1]

        def do() -> str:
            store.remove_timer(timer_id)
            return "Cancelled."

        return Confirm(f"Cancel {name}, due at {_clock(found[0][2])}?", do)

    def remember(text: str) -> str:
        if not text.strip():
            return "What should I remember?"
        store.add_note(text.strip())
        return "I'll remember that."

    def recall_notes() -> str:
        notes = [text for _, text in store.notes()]
        return f"You asked me to remember: {' '.join(notes)}" if notes else "You have no notes."

    def forget_note(about: str) -> str | Confirm:
        found = _matching(store.notes(), about, lambda n: n[1])
        if not found:
            return "I don't have a note like that."
        if len(found) > 1:
            return f"Which note? {' Or: '.join(text for _, text in found)}"
        note_id, text = found[0]

        def do() -> str:
            store.remove_note(note_id)
            return "Deleted."

        return Confirm(f"Delete the note: {text.rstrip('.')}?", do)

    def open_app(name: str) -> str:
        key = name.strip().lower()
        if key not in apps:
            return f"I can't open {name}. I can open {', '.join(apps)}."
        start(apps[key])
        return f"Opening {key}."

    def named(arguments: dict, said: str) -> str | None:
        """The model must not swap in another app for one it cannot open."""
        key = arguments["name"].strip().lower()
        heard = said.lower().replace(" ", "")
        names = (key, *_ALIASES.get(key, ()))
        if (any(n.replace(" ", "") in heard for n in names)
                or re.search(r"\b(it|that|again)\b", said, re.IGNORECASE)):
            return None
        return f"I can only open: {', '.join(apps)}."

    def media(action: str) -> str:
        code, times = _KEYS[action]
        for _ in range(times):
            press(code)
        return _SAID.get(action, "Okay.")

    text, number = {"type": "string"}, {"type": "integer"}
    return Toolbox([
        Tool("set_timer", "Start a timer or reminder. Give either a delay or a clock time.",
             set_timer, {"label": {**text, "description": "what to remind about"},
                         "hours": number, "minutes": number, "seconds": number,
                         "at": {**text, "description": "clock time, 24-hour HH:MM"}},
             check=_timer_check),
        Tool("list_timers", "List the running timers and reminders.", list_timers),
        Tool("cancel_timer", "Cancel a timer or reminder.", cancel_timer, {"label": text}),
        Tool("remember", "Save a note the user wants kept.", remember, {"text": text}, ("text",)),
        Tool("recall_notes", "Read back the saved notes.", recall_notes),
        Tool("forget_note", "Delete a saved note.", forget_note, {"about": text}, ("about",)),
        Tool("open", "Open an application or website on the laptop.", open_app,
             {"name": {**text, "description": f"one of: {', '.join(apps)}"}}, ("name",), check=named),
        Tool("media", "Control music or video playback and the volume.", media,
             {"action": {**text, "enum": list(_KEYS)}}, ("action",)),
    ])
