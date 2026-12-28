"""The plug-in interface: what the model may call, how it is checked, run and reported."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

REFUSED = "Sorry, I couldn't do that."
FAILED = "Sorry, that didn't work."
BEHIND = "It's open, but I couldn't bring it to the front."
_TYPES = {"integer": int, "string": str}


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict | None  # None: the model sent something that is not JSON


class Said(str):
    """What Adam says. ok=False (failed, or needs a detail) stops any steps that follow."""

    def __new__(cls, text: str, ok: bool = True):
        said = super().__new__(cls, text)
        said.ok = ok
        return said


class Status(Enum):
    DONE = "done"  # a check saw it
    NEEDS_TAP = "needs_tap"  # ready, the user finishes it
    UNCONFIRMED = "unconfirmed"  # asked for, nothing to check it with
    BEHIND = "behind"  # it is open, but not in front
    FAILED = "failed"


@dataclass(frozen=True, eq=False)
class Confirm:
    """Ask first. do() acts on exactly what the question named."""
    question: str
    do: Callable[[], str]


@dataclass(frozen=True, eq=False)
class Action:
    """One thing about to be done, and how to tell that it happened."""
    target: str
    execute: Callable[[], object]
    done: str  # said only when verify() saw it
    unverified: str  # said when nothing could see it
    verify: Callable[[], Status] | None = None
    content: str = ""  # what is sent or saved, for the log
    question: str | None = None  # ask this, and wait for a yes, before doing it
    needs_tap: str = ""
    behind: str = BEHIND
    report: Callable[[], str] | None = None  # says it, when the outcome has its own words
    device: str = "laptop"  # where it happens


@dataclass(frozen=True)
class Capability:
    name: str
    description: str
    run: Callable[..., "str | Action"]  # an Action, or just something to say
    params: dict = field(default_factory=dict)  # name -> JSON schema
    required: tuple[str, ...] = ()
    # (arguments, the user's words) -> what to say instead when the words do not support the call
    check: Callable[[dict, str], str | None] | None = None
    risk: str = "free"  # "confirm": every action must carry a question
    devices: tuple[str, ...] = ("laptop",)
    # the user's words -> arguments to run this with, when the model must not decide
    intercept: Callable[[str], list[dict]] | None = None
    hidden: bool = False  # only reached through intercept; the model is not offered it
    verbs: str = ""  # words that must be said before a question can mean this
    # arguments -> "set a timer for ...": it changes something, so unless the words clearly
    # ask for that (see requested), this is put to the user as a question first
    ask: Callable[[dict], str] | None = None
    alone: str = ""  # a whole sentence that is clear enough without any of the verbs
    private: bool = False  # names people or carries their words: kept out of the logs

    def spec(self) -> dict:
        return {"type": "function", "function": {
            "name": self.name, "description": self.description,
            "parameters": {"type": "object", "properties": self.params,
                           "required": list(self.required)}}}

    def accepts(self, arguments) -> bool:
        if not isinstance(arguments, dict) or not set(self.required) <= set(arguments):
            return False
        for key, value in arguments.items():
            schema = self.params.get(key)
            if schema is None or type(value) is not _TYPES[schema["type"]]:
                return False
            negative = isinstance(value, int) and value < 0 and not schema.get("signed")
            if negative or value not in schema.get("enum", [value]):
                return False
        return True


_EXPLICIT = re.compile(r"\b(?:can|could|would|will) you\b|\bplease\b|\b(?:remind|wake) me\b|"
                       r"\bi(?:'d| would)? (?:want|need|like)\b|\bremember (?:that|this)\b",
                       re.IGNORECASE)
_STATEMENT = re.compile(r"^\W*(?:(?:hey|ok|okay|so|and|but) )?(?:adam\W+)?"
                        r"(?:i|i'll|i'm|i've|i'd|he|she|they|we|you|it|my)\b", re.IGNORECASE)
_NEGATED = re.compile(r"\b(?:don't|do not|never)\b(?! (?:let me )?forget)", re.IGNORECASE)


def requested(said: str, verbs: str) -> bool:
    """Do these words clearly ask for it? "I'll be 10 minutes late" asks for nothing."""
    said = said.replace("\u2019", "'")
    if not re.search(verbs, said, re.IGNORECASE) or _NEGATED.search(said):
        return False
    return bool(_EXPLICIT.search(said)) or not _STATEMENT.match(said)


_REMARK = re.compile(r"^\W*(?:(?:okay|ok|so),? )?(?:no|nothing|that|there|the)\b", re.IGNORECASE)


def remark(said: str) -> bool:
    """Something said about things, not a request: "nothing is playing on my phone"."""
    said = said.replace("\u2019", "'")
    return not _EXPLICIT.search(said) and bool(_STATEMENT.match(said) or _REMARK.match(said))


class Toolbox:
    def __init__(self, capabilities: list[Capability], log=None):
        self._tools = {c.name: c for c in capabilities}
        self._log = log

    def specs(self) -> list[dict]:
        return [c.spec() for c in self._tools.values() if not c.hidden]

    def intercept(self, said: str) -> list[ToolCall]:
        """Questions that are answered by looking, whatever the model would have said."""
        return [ToolCall(tool.name, arguments) for tool in self._tools.values()
                if tool.intercept for arguments in tool.intercept(said)]

    def private(self, name: str) -> bool:
        tool = self._tools.get(name)
        return bool(tool and tool.private)

    def doubtful(self, call: ToolCall, said: str) -> bool:
        """A call a question gives no grounds for."""
        tool = self._tools.get(call.name)
        return bool(tool and tool.verbs and not re.search(tool.verbs, said, re.IGNORECASE))

    def run(self, call: ToolCall, said: str | None = None) -> "Said | Confirm":
        """said: the user's words, when there are any to check the call against."""
        tool = self._tools.get(call.name)
        if tool is None or not tool.accepts(call.arguments):
            return Said(REFUSED, ok=False)
        if said is not None and tool.check and (instead := tool.check(call.arguments, said)):
            return Said(instead, ok=False)
        if (said is not None and tool.ask and not requested(said, tool.verbs)
                and not (tool.alone and re.fullmatch(tool.alone, said.strip(), re.IGNORECASE))):
            return Confirm(f"Do you want me to {tool.ask(call.arguments)}?",
                           lambda: self.run(call))
        try:
            result = tool.run(**call.arguments)
            if isinstance(result, str):
                return result if isinstance(result, Said) else Said(result)
            if tool.risk == "confirm" and not result.question:
                raise RuntimeError(f"{tool.name} must ask before acting")
        except Exception as e:  # whatever went wrong, do not claim it was done
            print(f"\n  tool error: {e}")
            return Said(FAILED, ok=False)
        if result.question:
            return Confirm(result.question, lambda: self._perform(tool, result))
        return self._perform(tool, result)

    def _perform(self, tool: Capability, action: Action) -> Said:
        try:
            action.execute()
            status = action.verify() if action.verify else Status.UNCONFIRMED
        except Exception as e:
            print(f"\n  tool error: {e}")
            status = Status.FAILED
        if self._log:
            try:
                self._log.add(action.device, tool.name, action.target, action.content, status.value)
            except OSError as e:
                print(f"\n  could not write the action log: {e}")
        if action.report and status is not Status.UNCONFIRMED:
            return action.report()
        if status is Status.FAILED:
            return Said(FAILED, ok=False)
        return Said({Status.DONE: action.done, Status.NEEDS_TAP: action.needs_tap,
                     Status.UNCONFIRMED: action.unverified,
                     Status.BEHIND: action.behind}[status])


def _said(text: str) -> set[str]:
    return set(re.findall(r"[a-z']+", text.lower()))


def is_yes(text: str) -> bool:
    """Only a plain yes. "Yes, but don't" is not one."""
    said = _said(text)
    return (said <= {"yes", "yeah", "yep", "sure", "ok", "okay", "please", "do", "it", "go",
                     "ahead", "confirm", "call", "her", "him", "them"}
            and bool(said & {"yes", "yeah", "yep", "sure", "ok", "okay", "confirm", "ahead"}
                     or {"do", "it"} <= said))


def is_no(text: str) -> bool:
    said = _said(text)
    return (said <= {"no", "nope", "don't", "cancel", "never", "mind", "leave", "it", "please",
                     "thanks"}
            and bool(said & {"no", "nope", "don't", "cancel", "never", "leave"}))
