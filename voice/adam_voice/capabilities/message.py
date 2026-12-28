"""Writing a WhatsApp message: the chat is opened with the words filled in. You tap send."""

from __future__ import annotations

import re

from ..tools import Action, Capability, Said, Status

_LEAD = (r"(?:(?:hey|ok|okay) adam[,!]? )?(?:(?:actually|and|now|then|also),? )?"
         r"(?:(?:can|could|would) you )?(?:please )?")
_APP = r"(?: (?:on|in|over|via) whatsapp)?"
_P = r"(?P<person>(?!(?:me|us|it|this|that|a|an|the)\b)[\w'-]+(?: (?!(?:saying|that|on|in|i|i'm|" \
     r"i'll|we|instead)\b)[\w'-]+){0,2}?)"
_END = r"(?: instead)?"
_PATTERNS = [re.compile(_LEAD + body, re.IGNORECASE) for body in (
    r"(?:send|write)(?: a| an)?(?: whatsapp)?(?: message| text)?" + _APP + r" to " + _P + _APP
    + r"(?:,? (?:saying|that says|that)[,:]? (?P<text>.+)|" + _END + r"[.!?]*)",
    r"(?:send|write) " + _P + r" a(?: whatsapp)? (?:message|text)" + _APP
    + r"(?:,? (?:saying|that says|that)[,:]? (?P<text>.+)|" + _END + r"[.!?]*)",
    r"(?:message|text|whatsapp) " + _P + _APP
    + r"(?:(?:,? (?:saying|that)[,:]? |,? (?=i\b|i'm\b|i'll\b|we\b))(?P<text>.+)|" + _END
    + r"[.!?]*)",
    r"tell " + _P + r"(?:,? that |,? (?=i\b|i'm\b|i'll\b|i've\b|we\b))(?P<text>.+)")]
_PRONOUN = {"her", "him", "them"}


def parse(said: str) -> dict | None:
    words = said.strip().replace("\u2019", "'")
    for pattern in _PATTERNS:
        if found := pattern.fullmatch(words):
            return {"person": found["person"], "text": (found["text"] or "").strip()}
    return None


def capabilities(context) -> list[Capability]:
    def message(person: str, text: str = "") -> "Said | Action":
        request, state = context.request, context.state
        person, text = person.strip(), text.strip()
        if person.lower() in _PRONOUN:
            person = state.person()
            if not person:
                return Said("Who do you mean?", ok=False)
        if request.device != "phone" or request.target != "phone" or request.perform is None:
            return Said("I can't open WhatsApp chats from your laptop yet. "
                        "Ask me on your phone.", ok=False)
        if request.actions is not None and "whatsapp" not in request.actions:
            return Said("The app on your phone can't open chats yet. Update it.", ok=False)
        found = request.perform({"action": "find_contact", "name": person}) or {}
        status = found.get("status")
        if status == "ambiguous":
            options = found.get("options", [])[:3]
            state.mention("options", options)
            question = f"Which one: {' or '.join(options)}?"
            state.open_task("message", "which", question, person=person, options=options,
                            text=text)
            return Said(question, ok=False)
        if status != "found":
            state.close_task()
            return Said({"missing": f"I can't find {person} in your contacts.",
                         "denied": "Allow Adam to see your contacts, then ask again."}
                        .get(status, "Your phone didn't answer."), ok=False)
        label = found["label"]
        state.mention("person", label)
        if not text:
            question = f"What should I say to {label}?"
            state.open_task("message", "text", question, person=label)
            return Said(question, ok=False)
        state.close_task()
        answer, perform = {}, request.perform

        def report() -> Said:
            status = answer.get("status")
            if status == "opened":
                return Said(f"It's ready in {label}'s chat on WhatsApp. Just tap send.")
            if status == "launched":
                return Said(f"I sent it to {label}'s chat, though I can't see your screen. "
                            "Check it, then tap send.")
            return Said({"background": "Android won't let me open WhatsApp from the background. "
                                       "Open Adam and allow it to appear on top.",
                         "no_number": f"I don't have a usable number for {label}."}
                        .get(status, "I couldn't open that chat."), ok=False)

        order = {"action": "whatsapp", "name": label, "text": text}
        return Action("a chat", lambda: answer.update(perform(order) or {}), "",
                      "I asked your phone to open the chat, but it didn't say whether it did.",
                      report=report, device="phone",
                      verify=lambda: Status.DONE if answer else Status.UNCONFIRMED)

    def asked(said: str) -> list[dict]:
        found = parse(said)
        return [found] if found else []

    return [Capability(
        "message", "Open a WhatsApp chat with a message filled in. The user taps send. Leave "
        "text out if they have not said what to write.", message,
        {"person": {"type": "string"}, "text": {"type": "string"}}, ("person",), intercept=asked,
        devices=("laptop", "phone"), private=True,
        verbs=r"\b(send|message|text|whatsapp|tell|reply|let)\b",
        ask=lambda a: f"write a message to {a['person']}")]
