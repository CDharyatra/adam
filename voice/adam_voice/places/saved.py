"""Home and office, kept on this laptop."""

from __future__ import annotations

import json
from pathlib import Path


class SavedPlaces:
    def __init__(self, path: Path):
        self._path = Path(path)

    def _all(self) -> dict:
        return json.loads(self._path.read_text(encoding="utf-8")) if self._path.exists() else {}

    def get(self, name: str) -> dict | None:
        found = self._all().get(name)
        return {"point": tuple(found["point"]), "label": found["label"]} if found else None

    def set(self, name: str, point, label: str) -> None:
        everything = self._all()
        everything[name] = {"point": list(point), "label": label}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(everything), encoding="utf-8")
