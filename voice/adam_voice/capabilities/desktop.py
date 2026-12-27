"""Opening the listed apps, and the media and volume keys."""

from __future__ import annotations

import re

from .. import screen

from ..tools import Action, Capability, Said, Status

# Windows virtual keys, how often to press each, and what to call it
_KEYS = {"play": (0xB3, 1, "play/pause"), "pause": (0xB3, 1, "play/pause"),
         "play_pause": (0xB3, 1, "play/pause"), "next": (0xB0, 1, "next track"),
         "previous": (0xB1, 1, "previous track"), "volume_up": (0xAF, 5, "volume up"),
         "volume_down": (0xAE, 5, "volume down"), "mute": (0xAD, 1, "mute")}
_ALIASES = {"vs code": ("code",), "chrome": ("browser",), "file explorer": ("explorer", "files"),
            "calculator": ("calc",), "gmail": ("mail", "email"), "settings": ("setting",)}


def _spoken(app: str) -> str:
    return {"vs code": "VS Code", "youtube": "YouTube", "github": "GitHub"}.get(app, app.title())


def capabilities(context) -> list[Capability]:
    apps = context.apps

    def open_app(name: str) -> str | Action:
        key = name.strip().lower()
        if key not in apps:
            return Said(f"I can't open {name}. I can open {', '.join(apps)}.", ok=False)
        app = apps[key]
        request = context.request
        if request.cannot("open_app"):
            return Said("The app can't open things on your phone yet. "
                        "Say on my laptop to open it there.", ok=False)
        if request.target == "phone":
            if request.device != "phone":
                return Said("I can't send that to your phone from here.", ok=False)
            if not app.get("url"):
                return Said(f"A web page can't open {_spoken(key)} on your phone. "
                            "Say on my laptop to open it there.", ok=False)
            ready = f"Tap to open {_spoken(key)}."
            return Action(key, lambda: request.links.append(
                {"label": f"Open {_spoken(key)}", "url": app["url"]}), ready, ready,
                verify=lambda: Status.NEEDS_TAP, needs_tap=ready, device="phone")
        opened = f"I asked Windows to open {_spoken(key)}"
        target = {k: app[k] for k in ("site", "process", "title") if k in app}
        if not target:
            return Action(key, lambda: context.start(app["open"]), f"{opened}.", f"{opened}.")
        already: list[str] = []

        def start() -> None:
            if where := screen.bring(target, context):  # switch to it, don't open another
                already.append(where)
            else:
                context.start(app["open"])

        def verify() -> Status:
            if already:
                return Status.DONE if already[0] == "front" else Status.BEHIND
            return context.show(target)

        return Action(key, start, f"{_spoken(key)} is open.",
                      f"{opened}, but I can't see it yet.", verify=verify)

    def named(arguments: dict, said: str) -> str | None:
        """The model must not swap in another app for one it cannot open."""
        key = arguments["name"].strip().lower()
        heard = said.lower().replace(" ", "")
        names = (key, *_ALIASES.get(key, ()))
        if (any(n.replace(" ", "") in heard for n in names)
                or re.search(r"\b(it|that|again)\b", said, re.IGNORECASE)):
            return None
        return f"I can only open: {', '.join(apps)}."

    def media(action: str) -> str | Action:
        if context.request.target == "phone":
            return Said("A web page can't control your phone's media. "
                        "Say on my laptop to control the laptop.", ok=False)
        code, times, label = _KEYS[action]

        def tap() -> None:
            for _ in range(times):
                context.press(code)

        return Action(label, tap, f"I pressed {label}.", f"I pressed {label}.")

    return [
        Capability("open", "Open an application or website on the laptop.", open_app,
                   {"name": {"type": "string", "description": f"one of: {', '.join(apps)}"}},
                   ("name",), check=named),
        Capability("media", "Control music or video playback and the volume.", media,
                   {"action": {"type": "string", "enum": list(_KEYS)}}, ("action",)),
    ]
