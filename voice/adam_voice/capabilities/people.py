"""Finding who was meant, and looking after the laptop's copy of the contacts."""

from __future__ import annotations

import re
from urllib.parse import quote

from ..tools import Capability, Said

_FORGET = re.compile(r"\W*(?:please )?(?:forget|delete|remove|erase) (?:all )?(?:of )?my contacts"
                     r"(?: (?:from|on) (?:the |my )?(?:laptop|computer))?\W*", re.IGNORECASE)
_SHARE = re.compile(r"\W*(?:please )?(?:copy|share|sync) my contacts"
                    r"(?: (?:again|to (?:the |my )?(?:laptop|computer)))?\W*", re.IGNORECASE)


def find(context, spoken: str) -> dict:
    """{"status": "found", "label"}, {"status": "ambiguous", "options"}, or why not.
    The laptop's copy knows names by sound and earlier choices; the phone is asked otherwise."""
    state, request = context.state, context.request
    matches = context.contacts.match(spoken)
    chosen = context.contacts.chosen(spoken)
    if len(matches) > 1:
        state.mention("options", matches[:3])
        state.mention("asked_name", spoken)
        if chosen not in matches:
            return {"status": "ambiguous", "options": matches[:3]}
    name = chosen if chosen in matches else (matches[0] if matches else spoken)
    if request.device == "phone" and request.perform is not None:
        return request.perform({"action": "find_contact", "name": name}) or {}
    if matches:
        return {"status": "found", "label": name}
    return {"status": "missing" if context.contacts.people() else "none"}


def chat_link(number: str, text: str) -> str:
    """WhatsApp's own chat link."""
    return f"https://wa.me/{re.sub(r'[^0-9]', '', number)}?text={quote(text, safe='')}"


def capabilities(context) -> list[Capability]:
    def forget_contacts() -> Said:
        context.contacts.forget()
        return Said("I've deleted my copy of your contacts. I won't copy them again unless you "
                    "say: share my contacts again.")

    def share_contacts() -> Said:
        context.contacts.share_again()
        return Said("Okay. They'll come over the next time your phone connects, if the app "
                    "is allowed to see them.")

    both = ("laptop", "phone")
    return [
        Capability("forget_contacts", "Delete the laptop's copy of the user's contacts.",
                   forget_contacts, devices=both, hidden=True,
                   intercept=lambda said: [{}] if _FORGET.fullmatch(said.strip()) else []),
        Capability("share_contacts", "Copy the user's contacts to the laptop again.",
                   share_contacts, devices=both, hidden=True,
                   intercept=lambda said: [{}] if _SHARE.fullmatch(said.strip()) else []),
    ]
