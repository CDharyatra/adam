"""One file per app. Each defines capabilities(context); they are found automatically."""

from __future__ import annotations

import importlib
import os
import pkgutil
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from .. import windows
from ..store import Store
from ..tools import Status, Toolbox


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
