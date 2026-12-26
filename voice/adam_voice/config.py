from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


class MissingModel(Exception):
    pass


@dataclass(frozen=True)
class Config:
    models_dir: Path
    sections: dict

    def __getitem__(self, section: str) -> dict:
        return self.sections[section]

    def require(self, *relative_paths: str) -> list[Path]:
        paths = [self.models_dir / p for p in relative_paths]
        missing = [p for p in paths if not p.exists()]
        if missing:
            raise MissingModel(
                f"Missing model file {missing[0]}. Run: python -m adam_voice.setup")
        return paths


def load_config(path: Path) -> Config:
    path = Path(path)
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return Config(path.parent / data.pop("models_dir"), data)
