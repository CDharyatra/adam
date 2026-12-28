"""Play, pause, skip, seek and volume, on the device meant."""

from __future__ import annotations

import re
import time

from ..tools import Action, Capability, Said, Status
from ..words import bare
from .sums import number

# volume on the laptop: virtual key, how many presses
_KEYS = {"volume_up": (0xAF, 5), "volume_down": (0xAE, 5)}
_WORDS = {"volume_up": "volume up", "volume_down": "volume down"}
COMMANDS = ("play", "pause", "next", "previous", "seek", "playing", *_KEYS, "mute", "unmute")

_LEAD = r"(?:(?:hey|ok|okay) adam[,!]? )?(?:(?:can|could|would) you )?(?:please )?"
_THING = r"(?: (?:it|this|that|(?:the |this |that |my )?(?:video|music|song|track|playback|one)))?"
_TAIL = (r"(?:,? please)?(?: (?:on|in) (?:my |the )?(?:laptop|computer|pc|phone)| (?:my|the) "
         r"(?:laptop|computer|pc|phone))?(?:,? please)?[\s.!?]*")
_PATTERNS = [(command, re.compile(_LEAD + pattern + _TAIL, re.IGNORECASE)) for command, pattern in (
    ("pause", rf"(?:pause{_THING}|stop (?:playing|the (?:video|music|song)))"),
    ("play", rf"(?:(?:resume|unpause|continue){_THING}(?: playing)?|play(?: it| the (?:video|music)| (?:some )?(?:music|songs))?)"),
    ("next", rf"(?:(?:play |go to )?(?:the )?next(?: one| song| track| video)?|skip{_THING})"),
    ("previous", r"(?:(?:play |go to |go back to )?(?:the )?(?:previous|last)"
                 r"(?: one| song| track| video)?|previous)"),
    ("playing", r"(?:what(?:'s| is)(?: currently)? playing(?: right now| now)?|what song is "
                r"(?:this|that|playing)|what am i listening to)"),
    ("volume_up", r"(?:volume up|louder|i can(?:'t|not) hear (?:it|that|anything)|turn (?:it|the volume|the sound) up|turn up the "
                  r"(?:volume|sound)|increase the volume)"),
    ("volume_down", r"(?:volume down|quieter|softer|(?:it(?:'s| is) )?too loud|turn (?:it|the volume|the sound) down|turn "
                    r"down the (?:volume|sound)|decrease the volume|lower the volume)"),
    ("mute", r"mute(?: it| the sound| the volume)?"),
    ("unmute", r"unmute(?: it| the sound| the volume)?"))]
_SEEK = re.compile(
    _LEAD + r"(?:(?:go|skip|jump|seek|move|wind)(?: the video| the song| it)? )?"
    r"(back|backwards|ahead|forward|forwards|rewind|fast forward)(?: by)? "
    r"(.+?) (seconds?|minutes?)(?: (?:in|of) (?:the |this )?(?:video|song|track))?" + _TAIL,
    re.IGNORECASE)


def parse(said: str) -> dict | None:
    said = bare(said)
    if found := _SEEK.fullmatch(said):
        amount = 1 if found[2].lower() in ("a", "an") else number(found[2])
        if amount is None:
            return None
        amount *= 60 if found[3].lower().startswith("minute") else 1
        back = found[1].lower() in ("back", "backwards", "rewind")
        return {"action": "seek", "seconds": int(-amount if back else amount)}
    for command, pattern in _PATTERNS:
        if pattern.fullmatch(said):
            return {"action": command}
    return None


def _length(seconds: int) -> str:
    seconds = abs(seconds)
    if seconds % 60 == 0 and seconds >= 60:
        return f"{seconds // 60} minute{'s' if seconds > 60 else ''}"
    return f"{seconds} seconds"


def capabilities(context) -> list[Capability]:
    def wait_for(seen) -> bool:
        deadline = time.monotonic() + min(context.timeout, 2.5)
        while not seen():
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.1)
        return True

    def laptop_mute(wanted: bool) -> str | Action:
        if context.speaker.muted() == wanted:
            return Said("Your laptop is already muted." if wanted else "Your laptop isn't muted.")
        word = "mute" if wanted else "unmute"
        done = f"{word.title()}d your laptop."
        return Action(word, lambda: context.speaker.set(wanted), done,
                      f"I tried to {word} your laptop, but it didn't change.",
                      verify=lambda: Status.DONE if context.speaker.muted() == wanted
                      else Status.UNCONFIRMED, report=lambda: Said(done))

    def on_laptop(command: str, seconds: int) -> str | Action:
        if command in _KEYS:
            code, times = _KEYS[command]

            def tap() -> None:
                for _ in range(times):
                    context.press(code)

            said = f"I pressed {_WORDS[command]} on your laptop."
            return Action(_WORDS[command], tap, said, said)
        if command in ("mute", "unmute"):
            return laptop_mute(command == "mute")
        before = context.media.now()
        if before is None:
            return Said("Nothing is playing on your laptop.", ok=False)
        if command == "playing":
            by = f" by {before.artist}" if before.artist else ""
            state = "is playing" if before.playing else "is paused"
            return Said(f"{before.title or 'Something'}{by} {state} on your laptop.")

        now = context.media.now
        checks = {
            "play": (lambda: now().playing, f"Playing on your laptop: {before.title}.",
                     "I asked your laptop to play, but it still looks paused."),
            "pause": (lambda: not now().playing, f"Paused on your laptop: {before.title}.",
                      "I asked your laptop to pause, but it still looks like it's playing."),
            "next": (lambda: now().title != before.title, "",
                     "I asked for the next one, but I can't see that it changed."),
            "previous": (lambda: now().title != before.title
                         or now().position < min(before.position, 5), "",
                         "I asked for the previous one, but I can't see that it changed."),
            "seek": (lambda: abs(now().position - max(before.position + seconds, 0)) < 6,
                     f"Went {'back' if seconds < 0 else 'forward'} {_length(seconds)} "
                     "on your laptop.",
                     "I asked your laptop to seek, but the position didn't move."),
        }
        seen, done, unseen = checks[command]

        def report() -> Said:
            if command in ("next", "previous"):
                return Said(f"Now on your laptop: {now().title}.")
            return Said(done)

        return Action(command, lambda: context.media.send(command, seconds), done, unseen,
                      verify=lambda: Status.DONE if wait_for(seen) else Status.UNCONFIRMED,
                      report=report)

    def on_phone(command: str, seconds: int, named: bool) -> str | Action:
        request, answer = context.request, {}
        if request.cannot("media"):
            return Said("The app can't control your phone's media yet. Update it.", ok=False)
        if request.perform is None:
            return Said("I can't reach your phone from here.", ok=False)
        answer.update(request.perform(
            {"action": "media", "command": command, "seconds": seconds}) or {})
        status = answer.get("status")
        sound = command in _KEYS or command in ("mute", "unmute")
        laptop_has_it = not sound and context.media.now() is not None
        if not named and laptop_has_it and (status == "nothing" or (
                status == "unsupported" and command in ("seek", "playing"))):
            return on_laptop(command, seconds)  # nothing here, so the laptop was meant
        if status == "nothing":
            return Said("Nothing is playing on your phone.", ok=False)
        if status == "playing_unknown":
            return Said("Something is playing on your phone, but I can't see what it is.")
        if status == "unsupported" and command == "seek":
            side = "left" if seconds < 0 else "right"
            way = "back" if seconds < 0 else "forward"
            return Said(f"I can't seek on your phone. Double-tap the {side} side of the video "
                        f"to go {way}.", ok=False)
        if command in ("mute", "unmute"):
            if status == "already":
                return Said("Your phone is already muted." if command == "mute"
                            else "Your phone isn't muted.")
            if status != "done":
                return Said(f"I tried to {command} your phone, but it didn't change.", ok=False)
            done = f"{command.title()}d your phone."
            return Action(command, lambda: None, done, done, device="phone",
                          verify=lambda: Status.DONE)
        if status == "already":
            return Said("It's already playing on your phone.")
        words = {"play": "Playing", "pause": "Paused"}
        if status == "done":
            text = (f"{words[command]} on your phone." if command in words
                    else f"Done: {_WORDS.get(command, command)} on your phone.")
        elif status == "sent":
            text = (f"I pressed {_WORDS.get(command, command)} on your phone, "
                    "but I can't tell if it worked.")
        else:
            return Said("Your phone didn't say whether that worked.", ok=False)
        return Action(command, lambda: None, text, text, device="phone",
                      verify=lambda: Status.DONE)

    def media(action: str, seconds: int = 0) -> str | Action:
        request = context.request
        if request.target == "phone":
            return on_phone(action, seconds, request.named == "phone")
        return on_laptop(action, seconds)

    def asked(said: str) -> list[dict]:
        found = parse(said)
        return [found] if found else []

    return [Capability(
        "media", "Control music or video playback and the volume: play, pause, next, previous, "
        "seek (seconds, negative goes back), playing (what is on now).", media,
        {"action": {"type": "string", "enum": list(COMMANDS)},
         "seconds": {"type": "integer", "signed": True}}, ("action",), intercept=asked,
        devices=("laptop", "phone"),
        verbs=r"\b(play|pause|resume|stop|skip|next|previous|back|forward|volume|louder|quieter|"
              r"mute|unmute|sound|turn|what|which)\b")]
