"""Opening apps and websites, and looking whether they are open."""

from __future__ import annotations

import re

from .. import apps as programs
from .. import screen

from ..tools import Action, Capability, Said, Status

_ALIASES = {"vs code": ("code",), "chrome": ("browser",), "file explorer": ("explorer", "files"),
            "calculator": ("calc",), "gmail": ("mail", "email"), "settings": ("setting",)}


def _spoken(app: str) -> str:
    return {"vs code": "VS Code", "youtube": "YouTube", "github": "GitHub",
            "whatsapp": "WhatsApp"}.get(app, app.title())


# a question about what is open now, or news that something was closed
_STATE = re.compile(
    r"\b(?:is|are)\b(?:(?!\bto\b).){0,40}?\b(?:open|running|closed)\b"
    r"|\bstill (?:open|running|there)\b"
    r"|\bdid\b(?:(?!\bto\b).){0,30}?\bopen\b"
    r"|\bcheck(?: (?:it|that))? again\b"
    r"|\bcheck\b.{0,40}?\b(?:open|running|closed)\b"
    r"|\bi(?:'ve| have)?(?: just)? closed\b", re.IGNORECASE)


# "open X" and nothing else: run it, so the model can never reply from memory instead
_OPEN = re.compile(
    r"(?:(?:hey|ok|okay) adam[,!]? )?(?:(?:can|could|would) you )?(?:please )?(?:open|launch) "
    r"(?:up )?(.+?)(?: again)?(?: (?:on|in) (?:(?:my|the) )?(?:laptop|computer|pc|phone))?"
    r"(?: again)?(?:,? please)?[.!?]*", re.IGNORECASE)
_MORE = re.compile(r"\b(and|then|with|project|folder|file|chat|to|for)\b|,")
# asked for something done inside an app, which opening it does not do
_INSIDE = re.compile(r"\b(search|find|look up|play)\b", re.IGNORECASE)
NOT_INSIDE = " I can't search or play things inside apps yet."


def _names(app: str, said: str) -> bool:
    words = (app, *_ALIASES.get(app, ()))
    squashed = said.lower().replace(" ", "")
    return any(re.search(rf"\b{re.escape(w)}\b", said, re.IGNORECASE)
               or (len(w) > 4 and w.replace(" ", "") in squashed) for w in words)


def capabilities(context) -> list[Capability]:
    apps = context.apps

    def open_on_phone(key: str) -> str | Action:
        """The phone looks through its installed apps; we say what it reports."""
        request, answer = context.request, {}
        if request.cannot("open_app"):
            return Said("The app can't open things on your phone yet. "
                        "Say on my laptop to open it there.", ok=False)
        if request.device != "phone" or request.perform is None:
            return Said("I can't send that to your phone from here.", ok=False)

        def ask() -> None:
            order = {"action": "open_app", "name": key, "url": apps.get(key, {}).get("url")}
            answer.update(request.perform(order) or {})

        def outcome() -> Status:
            status = answer.get("status")
            if status in ("opened", "website", "launched"):
                request.memory.setdefault("opened", set()).add((key, "phone"))
                return Status.DONE
            return Status.FAILED if status else Status.UNCONFIRMED

        def report() -> Said:
            status, name = answer["status"], answer.get("label") or _spoken(key)
            if status == "opened":
                return Said(and_more(f"I opened {name} on your phone."))
            if status == "launched":
                return Said(f"Opening {name}, though I can't see your screen to check.")
            if status == "website":
                return Said(f"{name} isn't installed on your phone, so I opened its website.")
            if status == "ambiguous":
                return Said(f"Which one: {' or '.join(answer.get('options', []))}?", ok=False)
            if status == "missing":
                return Said(f"{name} isn't installed on your phone.", ok=False)
            if status == "background":
                return Said("Android won't let me open that from the background. Open Adam and "
                            "allow it to appear on top.", ok=False)
            return Said(f"I couldn't open {name} on your phone.", ok=False)

        return Action(key, ask, "", f"I asked your phone to open {_spoken(key)}, "
                      "but it didn't say whether it did.", verify=outcome, report=report,
                      device="phone")

    def open_app(name: str) -> str | Action:
        key = name.strip().lower()
        request = context.request
        if request.target == "phone":
            request.memory["subject"] = (key, "phone")
            return open_on_phone(key)
        if key not in apps:
            return open_installed(name.strip())
        app = apps[key]
        request.memory["subject"] = (key, "laptop")
        request.memory.setdefault("opened", set()).add((key, "laptop"))
        opened = f"I asked Windows to open {_spoken(key)}"
        target = {k: app[k] for k in ("site", "process", "title") if k in app}
        if not target:
            return Action(key, lambda: context.start(app["open"]),
                          and_more(f"{opened}."), and_more(f"{opened}."))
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

        return Action(key, start, and_more(f"{_spoken(key)} is open."),
                      and_more(f"{opened}, but I can't see it yet."), verify=verify)

    def open_installed(name: str) -> str | Action:
        found = programs.match(name, context.installed())
        if not found:
            return Said(f"{name} isn't installed on your laptop.", ok=False)
        if len(found) > 1:
            return Said(f"Which one: {' or '.join(label for label, _ in found[:3])}?", ok=False)
        label, app_id = found[0]
        context.request.memory["subject"] = (name.lower(), "laptop")
        return Action(label, lambda: context.start(f"shell:AppsFolder\\{app_id}"),
                      f"{label} is open.", f"I asked Windows to open {label}, but I can't see it "
                      "yet.", verify=lambda: context.show({"title": label}))

    def named(arguments: dict, said: str) -> str | None:
        """The model must not swap in another app for one it cannot open."""
        refusal = swapped(arguments, said)
        if refusal and not re.search(r"\b(open|launch|start)\b", said, re.IGNORECASE):
            context.unsupported(said)
            return "I can't do that yet."
        return refusal

    def swapped(arguments: dict, said: str) -> str | None:
        key = arguments["name"].strip().lower()
        if context.request.target == "phone" and context.request.device == "phone":
            if _names(key, said) or re.search(r"\b(it|that|again)\b", said, re.IGNORECASE):
                return None
            return "Which app should I open?"
        heard = said.lower().replace(" ", "")
        names = (key, *_ALIASES.get(key, ()))
        if (any(n.replace(" ", "") in heard for n in names)
                or re.search(r"\b(it|that|again)\b", said, re.IGNORECASE)):
            return None
        return "Which app should I open?"

    def asked_open(said: str) -> list[dict]:
        bare = said.strip().rstrip(".!?").lower()
        if bare in apps:  # just the name, said on its own
            return [{"name": bare}]
        found = _OPEN.fullmatch(said.strip())
        if not found:
            return []
        name = re.sub(r"^(?:the|my) | app$", "", found[1].lower().strip())
        request = context.request
        if name in ("it", "that"):
            subject = request.memory.get("subject")
            return [{"name": subject[0]}] if subject else []
        if (_MORE.search(name) or len(name.split()) > 3
                or name.split()[0] in ("a", "an", "some", "something", "any", "anything")):
            return []
        if request.target == "phone" and request.device == "phone":
            return [{"name": name}]
        known = next((app for app in apps if _names(app, name)), None)
        if known:
            return [{"name": known}]
        return [{"name": name}] if name else []

    def and_more(reply: str) -> str:
        return reply + NOT_INSIDE if _INSIDE.search(context.request.words) else reply

    def asked_state(said: str) -> list[dict]:
        if not _STATE.search(said):
            return []
        memory = context.request.memory
        known = [*apps, *(name for name, _ in memory.get("opened", ()))]
        named_apps = list(dict.fromkeys(k for k in known if _names(k, said)))
        if not named_apps and (subject := memory.get("subject")) and re.search(
                r"\b(it|that|again|closed)\b", said, re.IGNORECASE):
            named_apps = [subject[0]]
        return [{"name": name} for name in named_apps]

    def check_open(name: str) -> Said:
        """Look now. Nothing said or done earlier counts as evidence."""
        key, request = name.strip().lower(), context.request
        memory, shown = request.memory, _spoken(key)
        opened = memory.get("opened", set())
        last = memory.get("subject")
        where = request.named or (last[1] if last and last[0] == key else None) or (
            "laptop" if (key, "laptop") in opened else request.device)
        memory["subject"] = (key, where)
        if where == "phone":
            if (key, "phone") in opened:
                return Said(f"I opened {shown} on your phone earlier, "
                            "but I can't tell if it's still open.")
            return Said(f"I can't tell whether {shown} is open on your phone. "
                        "Android doesn't let me see that.")
        target = {k: v for k, v in apps.get(key, {}).items() if k in ("site", "process", "title")}
        if not target:
            return Said(f"I can't check {shown}. I can check {', '.join(apps)}.", ok=False)
        found = screen.find(target, context)
        hidden = " That window is minimised." if found.window and found.window.minimised else ""
        if "site" not in target:
            if found.window:
                return Said(f"I checked just now. Yes, {shown} is open.{hidden}")
            if found.running:
                return Said(f"I checked just now. No {shown} window is open, "
                            "though it's still running in the background.")
            return Said(f"I checked just now. No, {shown} isn't open.")
        browsers = " and ".join(found.browsers)
        if found.window:
            app = screen.BROWSERS[found.window.process.lower()]
            return Said(f"I checked just now. Yes, {shown} is open in a tab in {app}.{hidden}")
        if found.unread:
            return Said(f"I can't tell. I couldn't read the tabs of {found.unread} "
                        f"{browsers} window{'s' if found.unread > 1 else ''}.")
        if browsers:
            return Said(f"I checked just now. No, I looked at every tab in {browsers} and "
                        f"{shown} isn't one of them. {browsers} is still open.")
        if found.running:
            still = " and ".join(found.running)
            return Said(f"I checked just now. No. {still} has no window open, "
                        "though it's still running in the background.")
        return Said(f"I checked just now. No. No browser is open, so {shown} isn't either.")

    return [
        Capability("open", "Open an application or website, on the device the user is speaking "
                   "to unless they name the other.", open_app,
                   {"name": {"type": "string", "description":
                             "the app or website exactly as the user named it; never put a "
                             "different one"}},
                   ("name",), check=named, intercept=asked_open),
        Capability("check_open", "Look whether an app or website is open right now. Use it for "
                   "every question about that: earlier answers are out of date.", check_open,
                   {"name": {"type": "string"}}, ("name",), intercept=asked_state),
    ]
