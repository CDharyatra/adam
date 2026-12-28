"""Reads a sentence against the record: is it an answer, a change of mind, or something new?"""

from __future__ import annotations

import re
from datetime import datetime
from dataclasses import dataclass, field

from . import followups
from .capabilities import timers
from .tools import ToolCall, is_no, is_yes

_NEW = re.compile(r"\W*(?:new conversation|forget that|forget it all|start over)\W*", re.IGNORECASE)
_CANCEL = re.compile(r"\W*(?:(?:no|okay|ok)\W+)?(?:leave it|cancel(?: (?:that|it))?|never ?mind|"
                     r"forget it|don't send(?: it)?|stop)\W*", re.IGNORECASE)
# asked in the middle of something else: answered, and the task stays open
_ASIDE = re.compile(r"\W*(?:what(?:'s| is) (?:the )?(?:time|date|day)\b(?! (?:we|you))|what time is it|"
                    r"what day is it|what(?:'s| is) \w+ (?:plus|minus|times|into) )", re.IGNORECASE)
# a question with nobody in it is for Adam; "where are you?" is for the person
_QUESTION = re.compile(r"\W*(?:who|what|why|how|where|when|which)\b", re.IGNORECASE)
_PEOPLE = re.compile(r"\b(you|your|u|we|our|us|i|i'm|me|my)\b", re.IGNORECASE)
_DROP = re.compile(r"\W*(?:leave it|never ?mind|cancel that|forget it)\W*", re.IGNORECASE)
_CALL_THEM = re.compile(r"\W*(?:actually,? )?(?:call|ring|phone) (?:her|him|them)(?: instead)?\W*",
                        re.IGNORECASE)
_ORDINALS = {"first": 0, "1st": 0, "one": 0, "second": 1, "2nd": 1, "two": 1, "third": 2,
             "3rd": 2, "three": 2, "last": -1}
_SAY = re.compile(r"^(?:(?:just )?(?:say|tell (?:her|him|them))(?: that)?|bol (?:do|dena)(?: ki)?)"
                  r"[,:]? ", re.IGNORECASE)


@dataclass
class Turn:
    reply: str = ""                                  # say this and nothing else
    calls: list[ToolCall] = field(default_factory=list)  # run these
    then: str = ""                                   # say this after whatever answers it
    used: str = ""                                   # which context was used, for the log
    forget: bool = False                             # the conversation so far is to be dropped


def _pick(words: str, options: list[str]) -> str | None:
    said = re.findall(r"\w+", words.lower())
    names = [set(o.lower().split()) for o in options]
    shared = set.intersection(*names) if len(names) > 1 else set()
    found = [o for o, name in zip(options, names) if set(said) & (name - shared)]
    if len(found) == 1:
        return found[0]
    for word in said:  # "the second one" is the second
        if word in _ORDINALS and -len(options) <= _ORDINALS[word] < len(options):
            return options[_ORDINALS[word]]
    return None


def read(said: str, state, intercept=lambda words: [], contacts=None) -> Turn:
    """What the record makes of these words. An empty Turn means: nothing, carry on."""
    words = said.strip().replace("\u2019", "'")
    if _NEW.fullmatch(words):
        state.clear()
        return Turn(reply="Okay, I've forgotten it.", forget=True)
    if _CALL_THEM.fullmatch(words) and state.person():
        state.close_task()
        return Turn(calls=[ToolCall("call_contact", {"name": state.person()})], used="person")
    task = state.task()
    if not task and (found := followups.read(words, state, contacts)):
        return Turn(calls=found[0], reply=found[1], used="follow-up")
    if not task:
        return Turn(reply="Okay.", used="nothing to cancel") if _DROP.fullmatch(words) else Turn()
    filled, missing = task["filled"], task["missing"]
    who = filled.get("person", "")
    if _CANCEL.fullmatch(words):
        state.close_task()
        return Turn(reply="Okay, I left it.", used="cancelled the task")
    message = task["action"] == "message"
    again = (f"So, what should I tell {who}?" if message and missing == "text"
             else f"So, {task['question'][0].lower()}{task['question'][1:]}")
    if missing == "still":
        state.close_task()
        if is_yes(words):
            return Turn(calls=[ToolCall("message", {"person": who})], used="stale task")
        return Turn(reply="Okay, I left it.", used="stale task") if is_no(words) else Turn()
    general = message and _QUESTION.match(words) and not _PEOPLE.search(words)
    if _ASIDE.match(words) or (general and missing == "text") or intercept(words):
        return Turn(then="" if task["stale"] else again, used="aside, task kept")
    if task["stale"] and not message:
        state.close_task()
        return Turn()
    if task["stale"]:
        question = f"Still want to message {who}?"
        state.open_task(task["action"], "still", question, **filled)
        return Turn(reply=question, used="stale task")
    if missing == "person":
        state.close_task()
        call = {"person": words.strip(" .!?"), "text": filled.get("text", "")}
        return Turn(calls=[ToolCall("message", call)], used="answering: who")
    if missing == "when":
        if not timers.when(words, datetime.now()):
            return Turn()
        state.close_task()
        call = {"when": words, "label": filled.get("label", "")}
        return Turn(calls=[ToolCall("timer_answer", call)], used="answering: when")
    if missing == "text" and not message:
        return Turn(calls=[ToolCall(task["action"], {"text": _SAY.sub("", words)})],
                    used="answering: text")
    if missing == "text":
        return Turn(calls=[ToolCall("message", {"person": who, "text": _SAY.sub("", words)})],
                    used="answering: text")
    if missing == "which":
        chosen = _pick(words, filled["options"])
        if not chosen:
            return Turn(reply=task["question"], used="answering: which")
        if contacts and filled.get("person"):
            contacts.choose(filled["person"], chosen)
        state.close_task()
        call = {"person": chosen, "text": filled.get("text", "")}
        return Turn(calls=[ToolCall("message", call)], used="answering: which")
    return Turn()
