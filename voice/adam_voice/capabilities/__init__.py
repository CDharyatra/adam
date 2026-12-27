"""One file per app. Each defines capabilities(context); they are found automatically."""

from __future__ import annotations

import importlib
import os
import pkgutil
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from .. import windows
from ..store import Store
from ..tools import Status, Toolbox


@dataclass
class Request:
    """Who is asking: which device, where it is, in what words."""
    device: str = "laptop"
    location: tuple[float, float] | None = None
    accuracy: float | None = None  # metres
    words: str = ""
    links: list = field(default_factory=list)  # for the phone to open
    actions: set | None = None  # what the phone app can do; None: no limit stated

    def cannot(self, action: str) -> bool:
        """Would this need something on the phone that its app cannot do yet?"""
        return (self.device == "phone" and self.target == "phone"
                and self.actions is not None and action not in self.actions)

    @property
    def target(self) -> str:
        """The device to act on: the one named, else the one being spoken to."""
        if re.search(r"\b(laptop|computer|pc)\b", self.words, re.IGNORECASE):
            return "laptop"
        return "phone" if re.search(r"\bphone\b", self.words, re.IGNORECASE) else self.device


@dataclass
class Context:
    """What a capability may use. Tests replace the parts that touch the machine."""
    store: Store
    apps: dict = field(default_factory=dict)
    projects: dict = field(default_factory=dict)
    now: Callable[[], datetime] = datetime.now
    start: Callable[[str], object] = os.startfile
    press: Callable[[int], None] = windows.press
    run: Callable[[list], None] = windows.run
    titles: Callable[[], list] = windows.window_titles
    processes: Callable[[], list] = windows.process_names
    code: str | None = None
    timeout: float = 6.0  # how long to look for a window
    request: Request = field(default_factory=Request)
    places: object = None  # PlaceIndex, once map data is downloaded
    router: object = None
    saved: object = None  # SavedPlaces

    def seen(self, there: Callable[[], bool]) -> Status:
        deadline = time.monotonic() + self.timeout
        while not there():
            if time.monotonic() >= deadline:
                return Status.UNCONFIRMED
            time.sleep(0.2)
        return Status.DONE

    def window(self, *words: str) -> bool:
        return any(all(w.lower() in t.lower() for w in words) for t in self.titles())


def load(context: Context, log=None) -> Toolbox:
    found = []
    for module in sorted(m.name for m in pkgutil.iter_modules(__path__)):
        found += importlib.import_module(f"{__name__}.{module}").capabilities(context)
    return Toolbox(found, log)
