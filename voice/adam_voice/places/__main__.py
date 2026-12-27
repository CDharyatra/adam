"""Manage place data.

    python -m adam_voice.places add asia/india     (any Geofabrik region path)
    python -m adam_voice.places update             (fetch newer data for every region)
    python -m adam_voice.places status
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import urllib.request
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

from .importer import import_extract
from .index import PlaceIndex

DATA = Path(__file__).resolve().parents[2] / "data" / "places"
SOURCE = "https://download.geofabrik.de"


def _open(url: str):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "adam"}),
                                  timeout=60)


def _md5(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "md5").hexdigest()


def fetch(region: str) -> tuple[Path, str, str]:
    """The extract, checked against the published checksum; its date; its boundary."""
    base = f"{SOURCE}/{region.strip('/')}"
    url = f"{base}-latest.osm.pbf"
    with _open(f"{url}.md5") as r:
        wanted = r.read().decode().split()[0]
    with _open(f"{base}.poly") as r:
        boundary = r.read().decode()
    target = DATA / f"{region.strip('/').replace('/', '-')}.osm.pbf"
    with _open(url) as response:
        size = int(response.headers["Content-Length"])
        stamp = parsedate_to_datetime(response.headers["Last-Modified"]).date().isoformat()
        if not (target.exists() and _md5(target) == wanted):
            if shutil.disk_usage(DATA).free < size * 6 + 20 * 10**9:
                raise SystemExit(f"Not enough free disk for {size / 1e9:.1f} GB and its index.")
            print(f"Downloading {size / 1e9:.2f} GB from {url}")
            part = target.with_suffix(".part")
            with part.open("wb") as out:
                shutil.copyfileobj(response, out, 1 << 20)
            if _md5(part) != wanted:
                raise SystemExit("Checksum does not match; nothing was imported.")
            part.replace(target)
    return target, stamp, boundary


def add(region: str, index: PlaceIndex) -> None:
    extract, stamp, boundary = fetch(region)
    print("Reading places (this takes a while)...", flush=True)
    index.drop(region)
    import_extract(extract, region, index, lambda n: print(f"  {n:,} places", flush=True))
    index.finish(region, stamp, date.today().isoformat(), boundary)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("add", "update", "status"))
    parser.add_argument("region", nargs="?")
    args = parser.parse_args(argv)
    DATA.mkdir(parents=True, exist_ok=True)
    index = PlaceIndex(DATA / "places.db")
    if args.command == "add":
        if not args.region:
            parser.error("name a region, for example asia/india")
        add(args.region, index)
    elif args.command == "update":
        for name, *_ in index.regions():
            add(name, index)
    for name, data_date, imported, count in index.regions():
        age = (date.today() - datetime.fromisoformat(data_date).date()).days
        print(f"{name}: {count:,} places, data from {data_date} ({age} days old), "
              f"imported {imported}")
    print("Map data © OpenStreetMap contributors (ODbL).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
