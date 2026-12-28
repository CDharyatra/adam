"""Searching YouTube through its search link. Needs no key and no account."""

from __future__ import annotations

import re
from urllib.parse import quote_plus

from ..tools import Action, Capability, Said, Status
from ..words import bare

_DEVICE = r"(?: (?:on|in) (?:(?:my|the) )?(?:laptop|computer|pc|phone))?"
_LEAD = (r"(?:(?:hey|ok|okay) adam[,!]? )?(?P<next>(?:now|then|and) )?"
         r"(?:(?:can|could|would) you )?(?:please )?")
_END = _DEVICE + r"(?:,? please)?[\s.!?]*"
_SEARCH = [re.compile(_LEAD + body + _END, re.IGNORECASE) for body in (
    r"(?:(?:open (?:up )?)?youtube" + _DEVICE + r",? (?:and )?|(?:in|on) youtube,? )"
    r"(?:search|find|look up)(?: for)? (?P<query>.+?)",
    r"(?:search|look) (?:on |in )?youtube for (?P<query>.+?)",
    r"(?:search|find|look up)(?: for)? (?P<query>.+?) (?:on|in) youtube")]
# only means YouTube if that is what was just opened
_FOLLOW = re.compile(_LEAD + r"search(?: for)? (?P<query>.+?)" + _END, re.IGNORECASE)


_PICK = re.compile(r"(?:(?:can|could|would) you )?(?:please )?(?:play|open|click) (?:on )?(?:the )?"
                   r"(?:first|second|third|fourth|top|last) (?:video|result|one)[\s.!?]*",
                   re.IGNORECASE)


def capabilities(context) -> list[Capability]:
    follows: list[bool] = []

    def search_youtube(query: str) -> "Said | Action":
        request = context.request
        subject = request.memory.get("subject")
        device = request.named
        if not device and subject and subject[0] == "youtube" and (
                follows or re.match(r"\W*(now|then)\b", request.words, re.IGNORECASE)):
            device = subject[1]  # "now search..." is about the YouTube just opened
        follows.clear()
        device = device or request.device
        request.memory["subject"] = ("youtube", device)
        url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
        context.state.mention("link", url)
        done = f"Here are the YouTube results for {query} on your {device}."
        if device == "laptop":
            return Action("youtube", lambda: context.start(url), done,
                          f"I asked your browser to search YouTube for {query}, but I can't "
                          "see the results yet.", verify=lambda: context.show({"active": query}),
                          content=query)
        if request.device != "phone" or request.perform is None:
            return Said("I can't send that to your phone from here.", ok=False)
        if request.actions is not None and "open_link" not in request.actions:
            return Said("The app on your phone can't open searches yet. Update it.", ok=False)
        answer: dict = {}
        order = {"action": "open_link", "name": "youtube", "url": url}
        def report() -> Said:
            status = answer.get("status")
            if status == "opened":
                return Said(done)
            if status == "launched":
                return Said(f"Searching YouTube for {query}, though I can't see your screen "
                            "to check.")
            if status == "background":
                return Said("Android won't let me open that from the background. Open Adam and "
                            "allow it to appear on top.", ok=False)
            return Said("I couldn't search on your phone.", ok=False)

        return Action("youtube", lambda: answer.update(request.perform(order) or {}), done,
                      "I asked your phone to search, but it didn't say whether it did.",
                      verify=lambda: Status.DONE if answer else Status.UNCONFIRMED,
                      report=report, content=query, device="phone")

    def asked(said: str) -> list[dict]:
        follows.clear()
        for pattern in _SEARCH:
            if found := pattern.fullmatch(said.strip()):
                return [{"query": found["query"]}]
        subject, app = context.request.memory.get("subject"), context.state.app()
        if subject and subject[0] == "youtube" and (not app or app[0] == "youtube") and (found := _FOLLOW.fullmatch(said.strip())):
            follows.append(True)
            return [{"query": found["query"]}]
        return []

    def wanted(arguments: dict, said: str) -> str | None:
        """The model must not turn something it cannot do into a search."""
        if (re.search(r"\b(search|find|look|show)\b", said, re.IGNORECASE)
                and "spotify" not in said.lower()):
            return None
        context.unsupported(said)
        return "I can't do that yet."

    def pick_video() -> Said:
        return Said("I can't pick a video from the results yet. Tap the one you want.", ok=False)

    def asked_pick(said: str) -> list[dict]:
        return [{}] if _PICK.fullmatch(bare(said)) else []

    return [Capability(
        "pick_video", "", pick_video, intercept=asked_pick, hidden=True,
        devices=("laptop", "phone")), Capability(
        "search_youtube", "Search YouTube and show the results. It does not play a video.",
        search_youtube, {"query": {"type": "string"}}, ("query",), check=wanted,
        intercept=asked,
        devices=("laptop", "phone"), verbs=r"\b(search|find|look|show)\b")]
