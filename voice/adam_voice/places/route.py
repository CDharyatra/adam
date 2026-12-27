"""Driving times from Valhalla tiles built on this laptop. No traffic."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


class Router:
    def __init__(self, config: Path):
        import valhalla
        self._actor = valhalla.Actor(str(config))

    def minutes(self, points) -> float | None:
        request = {"locations": [{"lat": lat, "lon": lon} for lat, lon in points],
                   "costing": "auto", "directions_type": "none"}
        try:
            return self._actor.route(request)["trip"]["summary"]["time"] / 60
        except RuntimeError:  # no road near a point, or no way through
            return None


def load_router(folder: Path) -> Router | None:
    config = folder / "valhalla.json"
    return Router(config) if (folder / "routing.ready").exists() else None


def build(extract: Path, folder: Path) -> None:
    """Build road tiles for one extract. Takes a long while for a country."""
    import valhalla
    tiles = folder / "tiles"
    tiles.mkdir(parents=True, exist_ok=True)
    (folder / "routing.ready").unlink(missing_ok=True)
    config = subprocess.run(
        [sys.executable, "-m", "valhalla", "valhalla_build_config", "--mjolnir-tile-dir",
         str(tiles), "--mjolnir-tile-extract", "", "--mjolnir-concurrency", "6"],
        check=True, capture_output=True, text=True).stdout
    json.loads(config)
    (folder / "valhalla.json").write_text(config, encoding="utf-8")
    tool = Path(valhalla.__file__).parent / "bin" / "valhalla_build_tiles.exe"
    subprocess.run([str(tool), "-c", str(folder / "valhalla.json"), str(extract)], check=True)
    (folder / "routing.ready").write_text("ok", encoding="utf-8")
