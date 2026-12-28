"""Every action Adam took, one JSON line each. Stays on this laptop."""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path


class ActionLog:
    def __init__(self, path: Path):
        self._path = Path(path)

    def add(self, device: str, action: str, target: str, content: str, result: str) -> None:
        if secret(target, content):
            target = content = HIDDEN
        entry = {"time": datetime.now().isoformat(timespec="seconds"), "device": device,
                 "action": action, "target": target, "content": content, "result": result}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def entries(self) -> list[dict]:
        if not self._path.exists():
            return []
        return [json.loads(line) for line in self._path.read_text(encoding="utf-8").splitlines()]


_SECRET = re.compile(r"\b(password|passcode|otp|one[- ]time (?:code|password)|pin|cvv)\b",
                     re.IGNORECASE)
HIDDEN = "[hidden: mentions a password or code]"


def secret(*texts: str) -> bool:
    return any(_SECRET.search(text or "") for text in texts)


def code_version() -> str:
    """The commit the running code came from, so a log shows whether a fix was in it."""
    try:
        out = subprocess.run(["git", "describe", "--always", "--dirty"], capture_output=True,
                             text=True, cwd=Path(__file__).parent, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        out = ""
    return out or "unknown"


class ConversationLog:
    """Every turn: the words, the tools called, what each returned and the reply. Local only."""

    def __init__(self, path: Path, version: str | None = None):
        self._path = Path(path)
        self._version = version or code_version()

    def add(self, turn: dict) -> None:
        if secret(turn.get("said"), turn.get("reply")):
            turn = {**turn, "said": HIDDEN, "reply": HIDDEN, "calls": []}
        entry = {"time": datetime.now().isoformat(timespec="seconds"), "version": self._version,
                 **turn}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def missed(self, words: str) -> None:
        """Something asked for that Adam cannot do yet."""
        if re.search(r"\b(message|text|whatsapp|e?-?mail|call|ring|sms|tell)\b", words, re.IGNORECASE):
            words = "(about a person or a message: not logged)"
        self.add({"said": words})
