"""Timers, alarms and reminders, kept by Adam itself."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from ..tools import Action, Capability, Said, Status
from .matching import matching

_DURATION = re.compile(r"(timer|alarm|reminder|([\w-]+\s+){0,3}(hours?|minutes?|seconds?)"
                       r"(\s+(timer|alarm|reminder))?)?", re.IGNORECASE)
_TIME_SAID = re.compile(
    r"\d|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|"
    r"forty|fifty|sixty|ninety|half|quarter|couple|few|noon|midnight|an hour|a minute|a second)\b",
    re.IGNORECASE)
HOW_LONG = Said("For how long, or at what time?", ok=False)


def _check(arguments: dict, said: str) -> str | None:
    return None if _TIME_SAID.search(said) else HOW_LONG


def _clock(t: datetime) -> str:
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def capabilities(context) -> list[Capability]:
    store, now = context.store, context.now

    def set_timer(label: str = "", hours: int = 0, minutes: int = 0, seconds: int = 0,
                  at: str = "") -> str | Action:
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
            return HOW_LONG
        if label:
            said = f"I'll remind you to {label} {when}."
        else:
            said = f"Timer set for {length}." if not clock else f"Alarm set {when}."
        return Action(
            label or name,
            lambda: store.add_timer(label or name, due, f"Reminder: {label}." if label
                                    else f"Your {name} is up."),
            said, "I couldn't check that the timer was saved.",
            verify=lambda: Status.DONE if any(t[1] == (label or name) for t in store.timers())
            else Status.FAILED,
            content=f"due {due:%Y-%m-%d %H:%M:%S}")

    def list_timers() -> str:
        items = [f"{label} at {_clock(due)}" for _, label, due, _ in store.timers()]
        return f"You have: {'; '.join(items)}." if items else "You have no timers."

    def cancel_timer(label: str = "") -> str | Action:
        found = matching(store.timers(), label, lambda t: t[1])
        if not found:
            return Said("I don't have a timer like that.", ok=False)
        if len(found) > 1:
            return Said(f"Which one: {', or '.join(t[1] for t in found)}?", ok=False)
        timer_id, name, due = found[0][0], found[0][1], found[0][2]
        return Action(name, lambda: store.remove_timer(timer_id), "Cancelled.",
                      "I couldn't check that it was cancelled.",
                      verify=lambda: Status.FAILED if any(t[0] == timer_id for t in store.timers())
                      else Status.DONE,
                      question=f"Cancel {name}, due at {_clock(due)}?")

    text, number = {"type": "string"}, {"type": "integer"}
    return [
        Capability("set_timer", "Start a timer or reminder. Give either a delay or a clock time.",
                   set_timer, {"label": {**text, "description": "what to remind about"},
                               "hours": number, "minutes": number, "seconds": number,
                               "at": {**text, "description": "clock time, 24-hour HH:MM"}},
                   check=_check),
        Capability("list_timers", "List the running timers and reminders.", list_timers),
        Capability("cancel_timer", "Cancel a timer or reminder.", cancel_timer, {"label": text}),
    ]
