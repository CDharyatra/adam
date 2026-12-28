"""Writing a WhatsApp message: the chat is opened with the words filled in. You tap send."""

from __future__ import annotations

import re

from ..tools import Action, Capability, Said, Status
from .people import chat_link, find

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
_SHARE = re.compile(
    _LEAD + r"(?:send|share|forward) (?:this|that|it|(?:this|that|the) (?:location|place|link|video))"
    r" (?:to|with) " + _P + _APP + r"[\s.!?]*", re.IGNORECASE)
_BARE = re.compile(_LEAD + r"(?:(?:send|write)(?: a| an)?(?: whatsapp)? (?:message|text)|message)"
                   + _APP + r"[\s.!?]*", re.IGNORECASE)


def _said_by_them(words: str, said: str) -> bool:
    """Is this mostly made of what the user said? The model must not write their messages."""
    mine = set(re.findall(r"[a-z0-9]+", said.lower()))
    theirs = re.findall(r"[a-z0-9]+", words.lower())
    return sum(w in mine for w in theirs) >= 0.7 * len(theirs)


def _only_their_words(arguments: dict, said: str) -> None:
    for key in ("person", "text"):
        if arguments.get(key) and arguments[key].lower() not in _PRONOUN \
                and not _said_by_them(arguments[key], said):
            arguments[key] = ""
_OPEN = [re.compile(_LEAD + body + r"[.!?]*", re.IGNORECASE) for body in (
    r"open(?: up)?(?: (?:my|the))?(?: whatsapp)? chat (?:with|for) " + _P + _APP,
    r"open " + _P + r"'s(?: whatsapp)? chat" + _APP,
    r"open (?P<person>her|his|their)(?: whatsapp)? chat" + _APP)]


def parse(said: str) -> dict | None:
    words = said.strip().replace("\u2019", "'")
    for pattern in _PATTERNS:
        if found := pattern.fullmatch(words):
            return {"person": found["person"], "text": (found["text"] or "").strip()}
    return None


def capabilities(context) -> list[Capability]:
    def message(person: str, text: str = "", just_open: bool = False) -> "Said | Action":
        request, state = context.request, context.state
        person, text = person.strip(), text.strip()
        if not person:
            state.open_task("message", "person", "Who should I message?", text=text)
            return Said("Who should I message?", ok=False)
        if person.lower() in ("his", "their"):
            person = "them"
        if person.lower() in _PRONOUN:
            person = state.person()
            if not person:
                return Said("Who do you mean?", ok=False)
        on_phone = request.device == "phone" and request.target == "phone" \
            and request.perform is not None
        if on_phone and request.actions is not None and "whatsapp" not in request.actions:
            return Said("The app on your phone can't open chats yet. Update it.", ok=False)
        found = find(context, person)
        status = found.get("status")
        both = re.split(r" and |, ", person)
        if status == "missing" and len(both) > 1:
            question = f"I can only open one chat at a time. Which first: {' or '.join(both)}?"
            state.open_task("message", "which", question, options=both, text=text)
            return Said(question, ok=False)
        if status == "ambiguous":
            options = found.get("options", [])[:3]
            state.mention("options", options)
            state.mention("asked_name", person)
            question = f"Which one: {' or '.join(options)}?"
            state.open_task("message", "which", question, person=person, options=options,
                            text=text)
            return Said(question, ok=False)
        if status != "found":
            state.close_task()
            return Said({"missing": f"I can't find {person} in your contacts.",
                         "denied": "Allow Adam to see your contacts, then ask again.",
                         "none": "I don't have your contacts on this laptop yet. Open Adam "
                                 "on your phone once, or ask me there."}
                        .get(status, "Your phone didn't answer."), ok=False)
        label = found["label"]
        state.mention("person", label)
        if not text and not just_open:
            question = f"What should I say to {label}?"
            state.open_task("message", "text", question, person=label)
            return Said(question, ok=False)
        state.close_task()
        if not on_phone:
            number = context.contacts.number(label)
            if not number:
                return Said(f"I don't have a usable number for {label} on this laptop.", ok=False)
            url = chat_link(number, text)
            said = (f"I opened the link to {label}'s WhatsApp chat in your browser. "
                    "Continue from there, and send it if it looks right.")
            return Action("a chat", lambda: context.start(url), said, said)
        answer, perform = {}, request.perform

        def report() -> Said:
            status = answer.get("status")
            if status in ("opened", "launched") and just_open:
                return Said(f"I opened {label}'s chat on WhatsApp.")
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

    def opening(said: str) -> list[dict]:
        words = said.strip().replace("\u2019", "'")
        for pattern in _OPEN:
            if opened := pattern.fullmatch(words):
                return [{"person": opened["person"]}]
        return []

    def share(person: str) -> "Said | Action":
        link = context.state.link()
        if not link:
            return Said("I can only send a link to something I opened. What should I write?",
                        ok=False)
        return message(person, link)

    def sharing(said: str) -> list[dict]:
        found = _SHARE.fullmatch(said.strip())
        return [{"person": found["person"]}] if found else []

    def asked(said: str) -> list[dict]:
        if _BARE.fullmatch(said.strip()):
            return [{"person": ""}]
        found = parse(said)
        return [found] if found else []

    return [Capability(
        "share_link", "Send the link to what was last opened.", share,
        {"person": {"type": "string"}}, ("person",), intercept=sharing,
        devices=("laptop", "phone"), private=True, hidden=True), Capability(
        "open_chat", "Open a person's WhatsApp chat.",
        lambda person: message(person, just_open=True), {"person": {"type": "string"}},
        ("person",), intercept=opening, devices=("laptop", "phone"), private=True, hidden=True),
        Capability(
        "message", "Open a WhatsApp chat with a message filled in. The user taps send. Leave "
        "text out if they have not said what to write.", message,
        {"person": {"type": "string"}, "text": {"type": "string"}}, ("person",), check=_only_their_words, intercept=asked,
        devices=("laptop", "phone"), private=True,
        verbs=r"\b(send|message|text|whatsapp|tell|reply|let)\b",
        ask=lambda a: f"write a message to {a['person']}")]
