"""Typing what was dictated into Notepad: written to a file, then opened. No key presses."""

from __future__ import annotations

import re
from pathlib import Path

from ..tools import Action, Capability, Said
from ..words import bare

_DEVICE = r"(?: (?:on|in) (?:(?:my|the) )?(?:laptop|computer|pc|phone))?"
_TYPE = re.compile(
    r"(?:(?:hey|ok|okay) adam[,!]? )?(?:(?:now|then|and) )?(?:(?:can|could|would) you )?"
    r"(?:please )?(?:(?:open (?:up )?notepad" + _DEVICE + r",? (?:and )?(?:then )?(?:type|write))|"
    r"type|write down)(?: that)? (.+?)(?: (?:in|into) (?:the |a )?notepad)?" + _DEVICE + r"[\s.!?]*",
    re.IGNORECASE)


_NOTHING_YET = re.compile(r"(?:(?:something|anything|some text|text)(?: (?:in|into) "
                          r"(?:the |a )?notepad|"
                          r" (?:in|into) (?:it|there))?)", re.IGNORECASE)


def capabilities(context) -> list[Capability]:
    def type_in_notepad(text: str) -> "Said | Action":
        request = context.request
        open_there = context.state.app() == ("notepad", "laptop") and not request.named
        if request.target == "phone" and not open_there:
            return Said("I can't type into apps on your phone. Say it again with \"on my "
                        "laptop\" and I'll type it into Notepad there.", ok=False)
        if _NOTHING_YET.fullmatch(text.strip(" .?!")):
            context.state.open_task("type_in_notepad", "text", "What should I type?")
            return Said("What should I type?", ok=False)
        context.state.close_task()
        folder = Path(context.store.path).parent / "typed"
        folder.mkdir(parents=True, exist_ok=True)
        stem = f"Adam {context.now():%H%M%S}"
        path = folder / f"{stem}.txt"

        def write() -> None:
            path.write_text(text, encoding="utf-8")
            context.run(["notepad.exe", str(path)])

        short = text if len(text) <= 60 else text[:57] + "..."
        request.memory["subject"] = ("notepad", "laptop")
        return Action("notepad", write, f'I typed "{short}" into Notepad.',
                      "I asked Notepad to open with your text, but I can't see it yet.",
                      verify=lambda: context.show({"process": "Notepad.exe", "title_has": [stem]}),
                      content=text)

    def asked(said: str) -> list[dict]:
        found = _TYPE.fullmatch(bare(said))
        return [{"text": found[1]}] if found else []

    return [Capability(
        "type_in_notepad", "Type or write down the user's own words in Notepad.", type_in_notepad,
        {"text": {"type": "string"}}, ("text",), intercept=asked, devices=("laptop", "phone"),
        verbs=r"\b(type|write|note|jot)\b",
        ask=lambda a: f'type "{a["text"][:60]}" into Notepad')]
