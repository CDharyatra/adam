"""Calling a contact from the phone. The number never leaves the phone."""

from __future__ import annotations

import re

from ..tools import Action, Capability, Said, Status

_CALL = re.compile(
    r"(?:(?:hey|ok|okay) adam[,!]? )?(?:(?:can|could|would) you )?(?:please )?"
    r"(?:call|ring|phone|dial) (?!(?:me|it|this|that)\b)(?P<name>[^,.?!]+?)"
    r"(?: (?:on|from) (?:(?:my|the) )?(?:phone|laptop|computer|pc))?(?:,? please)?[\s.!?]*",
    re.IGNORECASE)
_PHONE_FAILS = {
    "denied": "Allow Adam to see your contacts and make calls, then ask again.",
    "background": "Android won't let me start a call from the background. Open Adam and allow "
                  "it to appear on top.",
}


def capabilities(context) -> list[Capability]:
    def call_contact(name: str) -> "Said | Action":
        request = context.request
        if re.search(r"\b(laptop|computer|pc)\b", request.words, re.IGNORECASE):
            return Said("I can't make calls from your laptop.", ok=False)
        if request.device != "phone" or request.perform is None:
            return Said("I can only make calls when you ask on your phone.", ok=False)
        if request.actions is not None and "call" not in request.actions:
            return Said("The app on your phone can't make calls yet. Update it.", ok=False)
        found = request.perform({"action": "find_contact", "name": name}) or {}
        status = found.get("status")
        if status == "ambiguous":
            return Said(f"Which one: {' or '.join(found.get('options', [])[:3])}?", ok=False)
        if status == "missing":
            return Said(f"I can't find {name} in your contacts.", ok=False)
        if status != "found":
            return Said(_PHONE_FAILS.get(status, "Your phone didn't answer."), ok=False)
        label, perform, answer = found["label"], request.perform, {}
        context.state.mention("person", label)

        def report() -> Said:
            if answer.get("status") == "calling":
                return Said(f"Calling {label}.")
            return Said(_PHONE_FAILS.get(answer.get("status"), f"I couldn't call {label}."), ok=False)

        return Action(
            "a contact", lambda: answer.update(perform({"action": "call", "name": label}) or {}),
            f"Calling {label}.", f"I asked your phone to call {label}, but it didn't say whether "
            "it did.", question=f"Call {label}?", report=report, device="phone",
            verify=lambda: Status.DONE if answer else Status.UNCONFIRMED)

    def asked(said: str) -> list[dict]:
        found = _CALL.fullmatch(said.strip())
        if not found or len(found["name"].split()) > 3:
            return []
        return [{"name": re.sub(r"^my ", "", found["name"].strip(), flags=re.IGNORECASE)}]

    return [Capability(
        "call_contact", "Call a person from the user's contacts.", call_contact,
        {"name": {"type": "string"}}, ("name",), intercept=asked, risk="confirm",
        devices=("laptop", "phone"), private=True, verbs=r"\b(call|ring|phone|dial)\b")]
