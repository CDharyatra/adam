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

from .. import apps as programs, desk, screen
from ..media import WindowsMedia, WindowsSpeaker
from .. import windows as system
from ..contacts import Contacts
from ..state import State
from ..store import Store
from ..tools import Status, Toolbox


@dataclass
class Request:
    """Who is asking: which device, where it is, in what words."""
    device: str = "laptop"
    location: tuple[float, float] | None = None
    accuracy: float | None = None  # metres
    words: str = ""
    actions: set | None = None  # what the phone app can do; None: no limit stated
    memory: dict = field(default_factory=dict)  # this speaker's: what was last talked about
    perform: Callable[[dict], dict | None] | None = None  # have the phone do it

    @property
    def named(self) -> str | None:
        """The device said out loud, if one was."""
        if re.search(r"\b(laptop|computer|pc)\b", self.words, re.IGNORECASE):
            return "laptop"
        return "phone" if re.search(r"\bphone\b", self.words, re.IGNORECASE) else None

    def cannot(self, action: str) -> bool:
        """Would this need something on the phone that its app cannot do yet?"""
        return (self.device == "phone" and self.target == "phone"
                and self.actions is not None and action not in self.actions)

    @property
    def target(self) -> str:
        """The device to act on: the one named, else the one being spoken to."""
        return self.named or self.device


@dataclass
class Context:
    """What a capability may use. Tests replace the parts that touch the machine."""
    store: Store
    apps: dict = field(default_factory=dict)
    projects: dict = field(default_factory=dict)
    now: Callable[[], datetime] = datetime.now
    start: Callable[[str], object] = os.startfile
    press: Callable[[int], None] = system.press
    media: object = field(default_factory=WindowsMedia)
    speaker: object = field(default_factory=WindowsSpeaker)
    run: Callable[[list], None] = system.run
    windows: Callable[[], list] = desk.windows
    tabs: Callable[[int], list] = desk.tabs
    focus: Callable[[int], bool] = desk.focus
    processes: Callable[[], list] = system.process_names
    installed: Callable[[], object] = programs.installed
    unsupported: Callable[[str], None] = lambda words: None
    code: str | None = None
    timeout: float = 6.0  # how long to look for a window
    request: Request = field(default_factory=Request)
    state: State = field(default_factory=State)  # the conversation's record
    contacts: Contacts = field(default_factory=lambda: Contacts(None))
    places: object = None  # PlaceIndex, once map data is downloaded
    router: object = None
    saved: object = None  # SavedPlaces

    def show(self, target: dict) -> Status:
        """Wait for it to appear and put it in front."""
        deadline = time.monotonic() + self.timeout
        while (where := screen.bring(target, self)) is None:
            if time.monotonic() >= deadline:
                return Status.UNCONFIRMED
            time.sleep(0.2)
        return Status.DONE if where == "front" else Status.BEHIND


def load(context: Context, log=None) -> Toolbox:
    found = []
    for module in sorted(m.name for m in pkgutil.iter_modules(__path__)):
        found += importlib.import_module(f"{__name__}.{module}").capabilities(context)
    return Toolbox(found, log)
