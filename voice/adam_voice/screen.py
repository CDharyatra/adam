"""What is open on the laptop right now, and putting it in front.

A target is described by one of: "site" (a browser tab), "active" (the tab a window is showing),
"process" (its windows) or "title" (an exact window title, for Windows' own apps that share one process). "title_has" narrows a
process to windows whose titles contain every word. `desk` is anything with windows(),
tabs(handle), processes() and focus(handle).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

BROWSERS = {"msedge.exe": "Edge", "chrome.exe": "Chrome", "firefox.exe": "Firefox",
            "brave.exe": "Brave", "opera.exe": "Opera", "vivaldi.exe": "Vivaldi"}
# what browsers add after a tab's own title
_NOTES = re.compile(r"( - ((High )?[Mm]emory usage\b.*|Sleeping|Audio playing|Audio muted|Pinned))+$")
_UNREAD = re.compile(r"^\(\d+\+?\)\s*")
_DASH = r"\s[-–—|·]\s"


@dataclass(frozen=True)
class Window:
    handle: int
    title: str
    process: str
    minimised: bool = False


@dataclass(frozen=True, eq=False)
class Tab:
    name: str
    select: Callable[[], object]


@dataclass(frozen=True)
class Found:
    window: Window | None = None
    tab: Tab | None = None
    unread: int = 0  # browser windows whose tabs could not be listed
    browsers: tuple[str, ...] = ()  # browsers that have a window
    running: tuple[str, ...] = ()  # the target's processes (or browsers) still running


def shows(title: str, site: str) -> bool:
    """A tab of the site itself: its name, or a title ending "- name"."""
    title = _UNREAD.sub("", _NOTES.sub("", title).strip()).casefold()
    site = site.casefold()
    return title == site or re.search(_DASH + re.escape(site) + "$", title) is not None


def _window_shows(title: str, site: str) -> bool:
    """A browser window's title is its active tab, then the profile and browser."""
    parts = re.split(_DASH + r"|\sand \d+ more pages?", title.casefold())
    return site.casefold() in parts[:-1]


def find(target: dict, desk) -> Found:
    windows = desk.windows()
    if active := target.get("active"):  # only the tab already showing: a page just opened
        return Found(next((w for w in windows if w.process.lower() in BROWSERS
                           and _window_shows(w.title, active)), None))
    if site := target.get("site"):
        browsing = [w for w in windows if w.process.lower() in BROWSERS]
        names = tuple(dict.fromkeys(BROWSERS[w.process.lower()] for w in browsing))
        unread = 0
        for window in browsing:
            tabs = desk.tabs(window.handle)
            if not tabs:
                unread += 1
                if _window_shows(window.title, site):  # the tab showing is in the title
                    return Found(window, browsers=names)
                continue
            for tab in tabs:
                if shows(tab.name, site):
                    return Found(window, tab, browsers=names)
        running = tuple(BROWSERS[p] for p in BROWSERS
                        if p in {r.lower() for r in desk.processes()})
        return Found(unread=unread, browsers=names, running=running)
    if title := target.get("title"):
        return Found(next((w for w in windows if w.title == title), None))
    process, words = target["process"].lower(), target.get("title_has", ())
    for w in windows:
        if (w.process.lower() == process and w.title != "Program Manager"
                and all(word.lower() in w.title.lower() for word in words)):
            return Found(w)
    alive = process in {p.lower() for p in desk.processes()}
    return Found(running=(target["process"],) if alive else ())


def bring(target: dict, desk) -> str | None:
    """"front", "behind" (open, but Windows kept it back), or None (not found)."""
    found = find(target, desk)
    if found.window is None and found.unread:  # a minimised browser hides its tabs: bring them back
        for window in desk.windows():
            if window.minimised and window.process.lower() in BROWSERS:
                desk.focus(window.handle)
        found = find(target, desk)
    if found.window is None:
        return None
    if found.tab:
        found.tab.select()
    return "front" if desk.focus(found.window.handle) else "behind"
