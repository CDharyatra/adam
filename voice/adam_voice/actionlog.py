"""Every action Adam took, one JSON line each. Stays on this laptop."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


class ActionLog:
    def __init__(self, path: Path):
        self._path = Path(path)

    def add(self, device: str, action: str, target: str, content: str, result: str) -> None:
        entry = {"time": datetime.now().isoformat(timespec="seconds"), "device": device,
                 "action": action, "target": target, "content": content, "result": result}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def entries(self) -> list[dict]:
        if not self._path.exists():
            return []
        return [json.loads(line) for line in self._path.read_text(encoding="utf-8").splitlines()]


class ConversationLog:
    """Every turn: the words, the tools called, what each returned and the reply. Local only."""

    def __init__(self, path: Path):
        self._path = Path(path)

    def add(self, turn: dict) -> None:
        entry = {"time": datetime.now().isoformat(timespec="seconds"), **turn}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
