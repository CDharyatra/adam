"""Songs on Spotify, without its API: the phone's play-from-search, and search links.

Spotify's policy bans voice assistants from using its platform, so nothing here does.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from ..tools import Action, Capability, Said, Status
from ..words import bare

_ASK = r"(?:(?:can|could|would) you )?(?:please )?"
_APP = r" (?:on|in) spotify"
_DEVICE = r"(?: (?:on|in) (?:(?:my|the) )?(?:phone|laptop|computer|pc))?"
_END = _DEVICE + r"(?:,? please)?[\s.!?]*"
_PLAY = re.compile(_ASK + r"(?:play|put on) (?P<query>.+?)(?P<app>" + _APP + ")?" + _END,
                   re.IGNORECASE)
_SEARCH = re.compile(
    _ASK + r"(?:open spotify,? (?:and )?)?(?:search|find|look up)(?: for)? (?P<query>.+?)"
    r"(?P<app>" + _APP + ")?" + _END, re.IGNORECASE)
_THE_SONG = re.compile(r"(?:the|that|this) (?:song|track)", re.IGNORECASE)
# words about what is already there, not the name of something
_GENERIC = re.compile(r"(?:it|this|that|one|music|something|some .*|(?:the |my )?(?:video|music|"
                      r"(?:next|previous|last|first|second|third)\b.*))", re.IGNORECASE)


def capabilities(context) -> list[Capability]:
    state = context.state

    def on_spotify() -> bool:
        app = state.app()
        return bool(app and app[0] == "spotify")

    def play_music(query: str) -> "Said | Action":
        request = context.request
        state.mention("song", query)
        if request.target != "phone" or request.device != "phone":
            url = f"spotify:search:{quote(query)}"
            return Action("spotify", lambda: context.start(url), "",
                          f"I opened Spotify's search for {query}. Press play there.",
                          content=query)
        if request.perform is None:
            return Said("I can't reach your phone from here.", ok=False)
        if request.actions is not None and "play_search" not in request.actions:
            return Said("The app on your phone can't play songs yet. Update it.", ok=False)
        answer: dict = {}
        order = {"action": "play_search", "name": "spotify", "text": query}

        def report() -> Said:
            status = answer.get("status")
            if status == "done":
                return Said(f"Playing {query} on Spotify.")
            if status == "sent":
                return Said(f"I asked Spotify to play {query}, but I don't hear it start.")
            return Said({"background": "Android won't let me open Spotify from the background. "
                                       "Allow Adam to appear on top.",
                         "missing": "Spotify isn't installed on your phone."}
                        .get(status, "I couldn't ask Spotify to play that."), ok=False)

        return Action("spotify", lambda: answer.update(request.perform(order) or {}), "",
                      "I asked your phone, but it didn't say whether it did.", report=report,
                      content=query, device="phone",
                      verify=lambda: Status.DONE if answer else Status.UNCONFIRMED)

    def search_spotify(query: str) -> "Said | Action":
        request = context.request
        state.mention("song", query)
        if request.target != "phone" or request.device != "phone":
            url = f"spotify:search:{quote(query)}"
            return Action("spotify", lambda: context.start(url), "",
                          f"I opened Spotify's search for {query} on your laptop.", content=query)
        if request.perform is None:
            return Said("I can't reach your phone from here.", ok=False)
        answer: dict = {}
        order = {"action": "open_link", "name": "spotify",
                 "url": f"https://open.spotify.com/search/{quote(query)}"}

        def report() -> Said:
            status = answer.get("status")
            if status in ("opened", "launched", "done"):
                return Said(f"Searching Spotify for {query}.")
            return Said("Android won't let me open Spotify from the background. Allow Adam to "
                        "appear on top." if status == "background" else
                        "I couldn't search Spotify.", ok=False)

        return Action("spotify", lambda: answer.update(request.perform(order) or {}), "",
                      "I asked your phone, but it didn't say whether it did.", report=report,
                      content=query, device="phone",
                      verify=lambda: Status.DONE if answer else Status.UNCONFIRMED)

    def asked_play(said: str) -> list[dict]:
        found = _PLAY.fullmatch(bare(said))
        if not found:
            return []
        query = found["query"]
        if _THE_SONG.fullmatch(query):
            song = state.load_song()
            return [{"query": song}] if song else []
        if _GENERIC.fullmatch(query) or not (found["app"] or on_spotify()):
            return []
        return [{"query": query}]

    def asked_search(said: str) -> list[dict]:
        found = _SEARCH.fullmatch(bare(said))
        if not found or "youtube" in said.lower():
            return []
        return [{"query": found["query"]}] if found["app"] or on_spotify() else []

    text = {"type": "string"}
    return [
        Capability("play_music", "Play a song, artist or album by name on Spotify.", play_music,
                   {"query": text}, ("query",), intercept=asked_play, devices=("laptop", "phone"),
                   verbs=r"\b(play|put on|listen)\b"),
        Capability("search_spotify", "Search Spotify and show the results.", search_spotify,
                   {"query": text}, ("query",), intercept=asked_search,
                   devices=("laptop", "phone"), verbs=r"\b(search|find|look|show)\b"),
    ]
