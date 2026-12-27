"""The tool interface: what the model may call, and how a call is checked."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

REFUSED = "Sorry, I couldn't do that."
FAILED = "Sorry, that didn't work."
_TYPES = {"integer": int, "string": str}


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict | None  # None: the model sent something that is not JSON


@dataclass(frozen=True, eq=False)
class Confirm:
    """Ask first. do() acts on exactly what the question named."""
    question: str
    do: Callable[[], str]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    run: Callable[..., "str | Confirm"]  # returns what Adam says
    params: dict = field(default_factory=dict)  # name -> JSON schema
    required: tuple[str, ...] = ()
    # (arguments, the user's words) -> what to say instead when the words do not support the call
    check: Callable[[dict, str], str | None] | None = None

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
            if (isinstance(value, int) and value < 0) or value not in schema.get("enum", [value]):
                return False
        return True


class Toolbox:
    def __init__(self, tools: list[Tool]):
        self._tools = {t.name: t for t in tools}

    def specs(self) -> list[dict]:
        return [t.spec() for t in self._tools.values()]

    def run(self, call: ToolCall, said: str | None = None) -> str | Confirm:
        """said: the user's words, when there are any to check the call against."""
        tool = self._tools.get(call.name)
        if tool is None or not tool.accepts(call.arguments):
            return REFUSED
        if said is not None and tool.check and (instead := tool.check(call.arguments, said)):
            return instead
        try:
            result = tool.run(**call.arguments)
        except Exception as e:  # whatever went wrong, do not claim it was done
            print(f"\n  tool error: {e}")
            return FAILED
        if isinstance(result, Confirm):
            do = result.do

            def safely() -> str:
                try:
                    return do()
                except Exception as e:
                    print(f"\n  tool error: {e}")
                    return FAILED

            return Confirm(result.question, safely)
        return result


def _said(text: str) -> set[str]:
    return set(re.findall(r"[a-z']+", text.lower()))


def is_yes(text: str) -> bool:
    """Only a plain yes. "Yes, but don't" is not one."""
    said = _said(text)
    return (said <= {"yes", "yeah", "yep", "sure", "ok", "okay", "please", "do", "it", "go",
                     "ahead", "confirm"}
            and bool(said & {"yes", "yeah", "yep", "sure", "ok", "okay", "confirm", "ahead"}
                     or {"do", "it"} <= said))


def is_no(text: str) -> bool:
    said = _said(text)
    return (said <= {"no", "nope", "don't", "cancel", "never", "mind", "leave", "it", "please",
                     "thanks"}
            and bool(said & {"no", "nope", "don't", "cancel", "never", "leave"}))
