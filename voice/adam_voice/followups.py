"""Sentences that only mean something because of what was just done."""

from __future__ import annotations

import re

from .tools import ToolCall

_NO = r"(?:(?:no|actually|sorry),? )?"
_END = r"[\s.!?]*"
_AGAIN = re.compile(r"(?:(?:do|try|play|send|open) (?:that|it) again|again|repeat that|"
                    r"one more time|once more)" + _END, re.IGNORECASE)
_UNDO = re.compile(r"undo(?: (?:that|it|the last (?:one|thing)))?" + _END, re.IGNORECASE)
_SAME = re.compile(r"(?:and )?(?:do )?(?:the )?same(?: thing)? (?:for|to|with) (?P<other>.+?)"
                   + _END, re.IGNORECASE)
_DEVICE = re.compile(
    _NO + r"(?:(?:do|open|play|search|show|try) )?(?:(?:it|that) )?(?:again )?(?:on|in) "
    r"(?:my |the )?(?:laptop|computer|pc|phone)(?: instead)?" + _END, re.IGNORECASE)
_MEANT = re.compile(
    r"(?:no,? )?(?:i (?:meant|mean|said) )?(?:(?:on|in) )?(?P<app>spotify|youtube)(?: instead)?"
    + _END, re.IGNORECASE)
_OTHER = re.compile(_NO + r"(?:not that one,? )?(?:the other(?: \w+)?|not that one)" + _END,
                    re.IGNORECASE)
_SAID = re.compile(r"(?:no,? )?i said (?P<right>[\w' ]+?),? not (?P<wrong>[\w' ]+?)" + _END,
                   re.IGNORECASE)
_CHANGE = re.compile(_NO + r"(?:make (?:it|that)|change (?:it|that) to) (?P<value>.+?)"
                     r"(?: instead)?" + _END, re.IGNORECASE)

_SHIFT = re.compile(_NO + r"(?P<value>(?:half an|an?|[\w-]+) (?:hour|minute)s? (?:later|earlier))"
                    + _END, re.IGNORECASE)
_OPPOSITE = {"pause": "play", "play": "pause", "mute": "unmute", "unmute": "mute",
             "volume_up": "volume_down", "volume_down": "volume_up", "next": "previous",
             "previous": "next"}
_WHO = ("person", "name", "query", "destination", "place")  # what "the same for X" replaces
_APPS = {("search_youtube", "spotify"): "search_spotify", ("play_music", "youtube"):
         "search_youtube", ("search_spotify", "youtube"): "search_youtube"}
NOTHING = "There's nothing to repeat or change yet."


def read(words: str, state, contacts=None):
    """(calls, reply) for a follow-up, or None if these words are not one."""
    last = state.last()

    def call(tool: str, args: dict):
        return [ToolCall(tool, args)], ""

    def say(text: str):
        return [], text

    if _AGAIN.fullmatch(words):
        return call(last["tool"], last["args"]) if last else say(NOTHING)
    if _UNDO.fullmatch(words):
        if not last:
            return say(NOTHING)
        tool, args = last["tool"], last["args"]
        if tool == "media" and args.get("action") in _OPPOSITE:
            return call("media", {"action": _OPPOSITE[args["action"]]})
        if tool == "media" and args.get("action") == "seek":
            return call("media", {"action": "seek", "seconds": -args.get("seconds", 0)})
        if tool in ("set_timer", "timer_answer", "change_timer") and state.alarm():
            return call("cancel_timer", {"label": state.alarm()["name"]})
        if tool == "remember":
            return call("forget_note", {"about": args["text"]})
        return say("I can't undo that.")
    if found := _SAME.fullmatch(words):
        key = next((k for k in _WHO if last and k in last["args"]), None)
        if not key:
            return say(NOTHING)
        return call(last["tool"], {**last["args"], key: found["other"]})
    if _CHANGE.fullmatch(words) and last and last["tool"] in (
            "set_timer", "timer_answer", "change_timer"):
        return call("change_timer", {"when": _CHANGE.fullmatch(words)["value"]})
    if (found := _SHIFT.fullmatch(words)) and last and state.alarm():
        return call("change_timer", {"when": found["value"]})
    if (found := _SAID.fullmatch(words)) and last:
        wrong = re.compile(rf"\b{re.escape(found['wrong'])}\b", re.IGNORECASE)
        args = {k: wrong.sub(found["right"], v) if isinstance(v, str) else v
                for k, v in last["args"].items()}
        return call(last["tool"], args) if args != last["args"] else None
    if _DEVICE.fullmatch(words) and re.search(r"\b(it|that|instead)\b", words, re.IGNORECASE):
        return call(last["tool"], last["args"]) if last else say(NOTHING)
    if (found := _MEANT.fullmatch(words)) and re.search(
            r"\b(no|meant|mean|said|instead)\b", words, re.IGNORECASE) and last:
        tool = _APPS.get((last["tool"], found["app"].lower()))
        return call(tool, {"query": last["args"]["query"]}) if tool else None
    if _OTHER.fullmatch(words) and last:
        others = [o for o in state.options() if o != state.person()]
        if len(others) == 1 and "person" in last["args"]:
            if contacts and state.asked_name():
                contacts.choose(state.asked_name(), others[0])
            return call(last["tool"], {**last["args"], "person": others[0]})
        return say(f"Which one: {' or '.join(others)}?" if others else "Which one do you mean?")
    if _CHANGE.fullmatch(words) or _SAID.fullmatch(words):
        return say(NOTHING) if not last else None
    return None
