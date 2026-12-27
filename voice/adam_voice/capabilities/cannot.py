"""Saying no, and keeping a note of what was asked for so it can be added."""

from __future__ import annotations

from ..tools import Capability, Said


def capabilities(context) -> list[Capability]:
    def unsupported(request: str) -> Said:
        context.unsupported(context.request.words)
        asked = request.strip().rstrip(".!?")
        return Said(f"I can't {asked} yet.")

    return [Capability(
        "unsupported", "Call this when the request, or any part of it, has no other tool: "
        "sending messages or email, payments, changing settings, doing something inside an app. "
        "Never pick an unrelated tool instead, and never leave that part out. Questions are "
        "not this: who, what, why or how questions are answered in words.", unsupported,
        {"request": {"type": "string", "description":
                     "what cannot be done, as a short verb phrase, such as 'send WhatsApp messages'"}},
        ("request",), devices=("laptop", "phone"), verbs=r"(?!)")]
