"""Timers, reminders and notes, kept on this laptop in one SQLite file."""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime
from pathlib import Path


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.execute("create table if not exists timers "
                         "(id integer primary key, label text, due text, message text)")
        self._db.execute("create table if not exists notes (id integer primary key, text text)")
        self._db.execute("create table if not exists forgotten (text text)")

    def _query(self, sql: str, *values) -> list:
        with self._lock:
            return self._db.execute(sql, values).fetchall()

    def close(self) -> None:
        self._db.close()

    def add_timer(self, label: str, due: datetime, message: str) -> None:
        self._query("insert into timers (label, due, message) values (?, ?, ?)",
                    label, due.isoformat(), message)

    def timers(self) -> list[tuple[int, str, datetime, str]]:
        return [(i, label, datetime.fromisoformat(due), message) for i, label, due, message
                in self._query("select id, label, due, message from timers order by due")]

    def remove_timer(self, timer_id: int) -> None:
        self._query("delete from timers where id = ?", timer_id)

    def due(self, now: datetime) -> list[str]:
        """Messages for timers that have come due; each is returned once."""
        rows = self._query("delete from timers where due <= ? returning due, message",
                           now.isoformat())
        return [message for _, message in sorted(rows)]

    def add_note(self, text: str) -> None:
        self._query("insert into notes (text) values (?)", text)

    def notes(self) -> list[tuple[int, str]]:
        return self._query("select id, text from notes order by id")

    def remove_note(self, note_id: int) -> None:
        with self._lock, self._db:  # moved aside, never erased
            self._db.execute("begin")
            self._db.execute("insert into forgotten select text from notes where id = ?", (note_id,))
            self._db.execute("delete from notes where id = ?", (note_id,))

    def forgotten(self) -> list[str]:
        return [text for text, in self._query("select text from forgotten")]
