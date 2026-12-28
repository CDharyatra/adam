"""Timers, alarms and reminders, kept by Adam itself."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, timedelta

from ..tools import Action, Capability, Said, Status
from .matching import matching
from .sums import number as spoken

_DURATION = re.compile(r"((set )?((a|an|the) )?(timer|alarm|reminder)|timer|alarm|reminder|([\w-]+\s+){0,3}(hours?|minutes?|seconds?)"
                       r"(\s+(timer|alarm|reminder))?)?", re.IGNORECASE)
_TIME_SAID = re.compile(
    r"\d|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|"
    r"forty|fifty|sixty|ninety|half|quarter|couple|few|noon|midnight|an hour|a minute|a second)\b",
    re.IGNORECASE)
HOW_LONG = Said("For how long, or at what time?", ok=False)


_NO_TIME = re.compile(
    r"(?:(?:hey|ok|okay) adam[,!]? )?(?:(?:can|could|would) you )?(?:please )?"
    r"(?:set|create|make|add|start)(?: me)?(?: (?:an?|another))? (?:alarm|timer|reminder)"
    r"(?: for me)?(?: please)?[\s.!?]*", re.IGNORECASE)
_DELAY = re.compile(r"(?:(?:in|for|after) )?(?:(?P<half>half an)|(?P<n>[\w-]+)) "
                    r"(?P<unit>second|minute|hour)s?(?: (?:later|from now))?", re.IGNORECASE)
_CLOCK = re.compile(r"(?:(?:at|for|to) )?(?P<hour>[a-z]+|\d{1,2})(?:[: ](?P<minute>\d{2}|(?![ap]\.?m)[a-z]+))?"
                    r"(?: ?o'clock)?(?: ?(?P<half>a\.?m\.?|p\.?m\.?))?", re.IGNORECASE)


def when(words: str, now: datetime) -> dict | None:
    """set_timer's arguments for "6:30", "seven pm" or "in ten minutes"."""
    words = words.strip(" .!?").lower()
    if found := _DELAY.fullmatch(words):
        if found["half"]:
            return {"minutes": 30} if found["unit"] == "hour" else None
        n = 1 if found["n"] in ("a", "an") else spoken(found["n"])
        return {f"{found['unit']}s": int(n)} if n else None
    if not (found := _CLOCK.fullmatch(words)):
        return None
    hour = spoken(found["hour"])
    minute = spoken(found["minute"]) if found["minute"] else 0
    if hour is None or minute is None or not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    hour, minute, half = int(hour), int(minute), (found["half"] or "").replace(".", "")
    if half:
        hour = hour % 12 + (12 if half == "pm" else 0)
    elif 1 <= hour <= 12:  # whichever of the two comes next
        def wait(h):
            due = now.replace(hour=h, minute=minute, second=0, microsecond=0)
            return (due - now).total_seconds() % 86400 or 86400
        hour = min((hour % 12, hour % 12 + 12), key=wait)
    return {"at": f"{hour:02d}:{minute:02d}"}


def _clock(t: datetime) -> str:
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def capabilities(context) -> list[Capability]:
    store, now = context.store, context.now

    def check(arguments: dict, said: str) -> str | None:
        if _TIME_SAID.search(said):
            return None
        label = arguments.get("label", "").strip(" .")
        context.state.open_task("set_timer", "when", str(HOW_LONG),
                                label="" if _DURATION.fullmatch(label) else label)
        return HOW_LONG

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
        context.state.close_task()
        context.state.mention("alarm", {
            "name": label or name, "label": label, "due": due.strftime("%H:%M"),
            "kind": "at" if clock else "delay",
            "phone": bool(on_phone())})
        if phone := on_phone():
            if clock:
                order = {"command": "alarm", "hour": due.hour, "minute": due.minute}
                what = f"a {_clock(due)} alarm"
            else:
                order = {"command": "timer", "seconds": int(delay.total_seconds())}
                what = f"a {re.sub(r'(hour|minute|second)s', r'\1', length)} timer"
            what = what.replace("a 8", "an 8").replace("a 11", "an 11")
            return clock_order(phone, {**order, "name": label}, label or name,
                               f"I asked your phone's clock for {what}"
                               f"{f' to {label}' if label else ''}.")
        if label:
            said = f"I'll remind you to {label} {when}."
        else:
            said = f"Timer set for {length}." if not clock else f"Alarm set {when}."
        if context.request.target == "phone":  # an app too old to set it there
            said = said[:-1] + " on your laptop."
        return Action(
            label or name,
            lambda: store.add_timer(label or name, due, f"Reminder: {label}." if label
                                    else f"Your {name} is up."),
            said, "I couldn't check that the timer was saved.",
            verify=lambda: Status.DONE if any(t[1] == (label or name) for t in store.timers())
            else Status.FAILED,
            content=f"due {due:%Y-%m-%d %H:%M:%S}")

    def on_phone():
        """The way to the phone's clock, if that is where this belongs."""
        request = context.request
        mine = request.target == "phone" and request.device == "phone"
        return request.perform if mine and not request.cannot("clock") else None

    def clock_order(perform, order: dict, target: str, done: str) -> Action:
        answer: dict = {}

        def report() -> Said:
            status = answer.get("status")
            if status == "sent":
                return Said(done)
            if status == "background":
                return Said("Android won't let me use your clock from the background. Open Adam "
                            "and allow it to appear on top.", ok=False)
            return Said("Your phone's clock didn't take that.", ok=False)

        return Action(target, lambda: answer.update(perform({"action": "clock", **order}) or {}),
                      done, "I asked your phone, but it didn't say whether it did.",
                      verify=lambda: Status.DONE if answer else Status.UNCONFIRMED,
                      report=report, device="phone")

    def timer_answer(when_: str = "", label: str = "") -> "str | Action":
        times = when(when_, now())
        if not times:
            context.state.open_task("set_timer", "when", str(HOW_LONG), label=label)
            return HOW_LONG
        return set_timer(label=label, **times)

    def change_timer(when_: str) -> "str | Action":
        """"Make it 7 instead": set the new one in place of the last."""
        old = context.state.alarm()
        if not old:
            return Said("There's nothing to change yet.", ok=False)
        relative = re.fullmatch(r"(.+?) (later|earlier)", when_.strip(" .!?"), re.IGNORECASE)
        if relative and (by := when(relative[1], now())) and "at" not in by:
            step = timedelta(**by) * (1 if relative[2].lower() == "later" else -1)
            at = (datetime.strptime(old["due"], "%H:%M") + step).strftime("%H:%M")
            times = {"at": at}
        elif old["kind"] == "delay" and spoken(when_.strip(" .!?")):
            times = {"minutes": int(spoken(when_.strip(" .!?")))}
        else:
            times = when(when_, now())
        if not times:
            return Said("What time should it be instead?", ok=False)
        if not old["phone"]:
            mine = [t for t in store.timers() if t[1] == old["name"]]
            if mine:
                store.remove_timer(max(t[0] for t in mine))
        made = set_timer(label=old["label"], **times)
        if old["phone"] and isinstance(made, Action):
            said = made.report
            return replace(made, report=lambda: Said(
                f"{said()} The old one is still set in your clock; switch it off there."))
        return made

    def list_timers() -> "str | Action":
        if phone := on_phone():
            return clock_order(phone, {"command": "show_alarms"}, "alarms",
                               "I've opened the alarms on your phone.")
        items = [f"{label} at {_clock(due)}" for _, label, due, _ in store.timers()]
        return f"You have: {'; '.join(items)}." if items else "You have no timers."

    def cancel_timer(label: str = "") -> str | Action:
        if (phone := on_phone()) and not matching(store.timers(), label, lambda t: t[1]):
            return clock_order(phone, {"command": "show_alarms"}, "alarms",
                               "I've opened your phone's alarms. Tap the one to switch off.")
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

    def wording(a: dict) -> str:
        length = " ".join(f"{a[u]} {u[:-1]}{'s' if a[u] > 1 else ''}"
                          for u in ("hours", "minutes", "seconds") if a.get(u))
        when = f"at {a['at']}" if a.get("at") else f"in {length}"
        label = a.get("label", "").strip(" .")
        return f"set a reminder {when}" + (f" for {label}" if label else "")

    text, number = {"type": "string"}, {"type": "integer"}
    both = ("laptop", "phone")
    return [
        Capability("set_timer", "Start a timer or reminder. Give either a delay or a clock time.",
                   set_timer, {"label": {**text, "description": "what to remind about"},
                               "hours": number, "minutes": number, "seconds": number,
                               "at": {**text, "description": "clock time, 24-hour HH:MM"}},
                   check=check, intercept=lambda said: [{}] if _NO_TIME.fullmatch(said.strip())
                   else [], ask=wording, devices=both,
                   verbs=r"\b(remind|reminder|timer|alarm|wake)\b|\btell me\b|\bset\b",
                   # the answer to "For how long, or at what time?"
                   alone=r"(?:(?:for|in|at) )?(?:an?|half an?|[\w:]+)(?: and a half)? ?"
                         r"(?:hours?|minutes?|seconds?|a\.?m\.?|p\.?m\.?|o'clock)[.!]?|(?:at )?(?:noon|midnight)[.!]?"),
        Capability("timer_answer", "", lambda when, label="": timer_answer(when, label),
                   {"when": text, "label": text}, hidden=True, devices=both),
        Capability("change_timer", "", lambda when: change_timer(when), {"when": text},
                   hidden=True, devices=both),
        Capability("list_timers", "List the running timers and reminders.", list_timers,
                   devices=both),
        Capability("cancel_timer", "Cancel a timer or reminder.", cancel_timer, {"label": text},
                   devices=both),
    ]
