"""The structured record of the conversation, shared by laptop voice and every phone.

Encrypted on disk, and removed once the conversation is over.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from . import secure

CONVERSATION_S = 30 * 60  # this long without a word and it is over
QUESTION_S = 2 * 60       # an unanswered question
APP_S = 10 * 60           # the app being used
KEEP_ACTIONS = 10


class State:
    def __init__(self, path: Path | None = None, now: Callable[[], float] = time.time):
        """path None: kept in memory only."""
        self._path, self._now = Path(path) if path else None, now
        self._memory: dict = {}

    def _load(self) -> dict:
        data = (secure.read(self._path) or {}) if self._path else self._memory
        if data and self._now() - data.get("at", 0) > CONVERSATION_S:
            self.clear()
            return {}
        return data

    def _set(self, key: str, value) -> None:
        data = {**self._load(), "at": self._now()}
        data[key] = value
        if value is None:
            del data[key]
        if self._path:
            secure.write(self._path, data)
        else:
            self._memory = data

    def clear(self) -> None:
        self._memory = {}
        if self._path:
            self._path.unlink(missing_ok=True)

    # the unfinished task and the question it is waiting on

    def open_task(self, action: str, missing: str, question: str, **filled) -> None:
        self._set("task", {"action": action, "missing": missing, "question": question,
                           "filled": filled, "asked": self._now()})

    def task(self) -> dict | None:
        task = self._load().get("task")
        return task and {**task, "stale": self._now() - task["asked"] > QUESTION_S}

    def close_task(self) -> None:
        if self._load().get("task"):
            self._set("task", None)

    # what was mentioned and done

    def mention(self, kind: str, value) -> None:
        self._set(kind, value)

    def last(self) -> dict | None:
        """The last thing run: its tool and arguments."""
        return self._load().get("last")

    def alarm(self) -> dict | None:
        return self._load().get("alarm")

    def link(self) -> str | None:
        """The address of what was last opened, to send on."""
        return self._load().get("link")

    def asked_name(self) -> str | None:
        """The spoken name those options were for."""
        return self._load().get("asked_name")

    def options(self) -> list[str]:
        """The names last offered to choose between."""
        return self._load().get("options", [])

    def load_song(self) -> str | None:
        return self._load().get("song")

    def person(self) -> str | None:
        return self._load().get("person")

    def app(self) -> tuple[str, str] | None:
        """(app, device) in use."""
        app = self._load().get("app")
        return (app[0], app[1]) if app and self._now() - app[2] <= APP_S else None

    def using(self, app: str, device: str) -> None:
        self._set("app", [app, device, self._now()])

    def did(self, action: str, device: str, ok: bool) -> None:
        done = [*self._load().get("actions", []), {"action": action, "device": device, "ok": ok}]
        self._set("actions", done[-KEEP_ACTIONS:])

    def actions(self) -> list[dict]:
        return self._load().get("actions", [])
