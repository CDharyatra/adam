"""The place index: one SQLite file built from OpenStreetMap extracts."""

from __future__ import annotations

import math
import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
create table if not exists places (id integer primary key, region text, kind text, name text,
    alt text, brand text, area text, hours text, iata text, rank integer, lat real, lon real);
create table if not exists regions (name text primary key, data_date text, imported text,
    count integer, boundary text);
"""
INDEXES = """
create index if not exists places_kind on places (kind, lat);
create virtual table if not exists names using fts5 (name, alt, content='places',
    content_rowid='id', tokenize='unicode61 remove_diacritics 2');
insert into names (names) values ('rebuild');
"""
FIELDS = "region, kind, name, alt, brand, area, hours, iata, rank, lat, lon"


@dataclass(frozen=True)
class Place:
    kind: str
    name: str
    alt: str
    brand: str
    area: str
    hours: str
    iata: str
    rank: int  # how notable the data says it is
    lat: float
    lon: float

    @property
    def point(self) -> tuple[float, float]:
        return self.lat, self.lon


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(h))


def _box(centre: tuple[float, float], radius_km: float) -> tuple[float, float, float, float]:
    dlat = radius_km / 111
    dlon = dlat / max(math.cos(math.radians(centre[0])), 0.2)
    return centre[0] - dlat, centre[0] + dlat, centre[1] - dlon, centre[1] + dlon


def inside(point: tuple[float, float], rings: list[list[tuple[float, float]]]) -> bool:
    """Is the point inside the boundary? Rings are lists of (lat, lon)."""
    lat, lon = point
    hit = False
    for ring in rings:
        for (a_lat, a_lon), (b_lat, b_lon) in zip(ring, ring[1:] + ring[:1]):
            if (a_lat > lat) != (b_lat > lat):
                if lon < a_lon + (lat - a_lat) / (b_lat - a_lat) * (b_lon - a_lon):
                    hit = not hit
    return hit


def parse_poly(text: str) -> list[list[tuple[float, float]]]:
    """Geofabrik's .poly boundary: named rings of "lon lat" lines."""
    rings, ring = [], None
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) == 2 and ring is not None:
            ring.append((float(parts[1]), float(parts[0])))
        elif parts == ["END"]:
            if ring:
                rings.append(ring)
            ring = None
        elif parts:
            ring = []
    return rings


class PlaceIndex:
    def __init__(self, path: Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.executescript(SCHEMA)

    def _query(self, sql: str, values=()) -> list:
        with self._lock:
            return self._db.execute(sql, values).fetchall()

    def close(self) -> None:
        self._db.close()

    def add(self, rows) -> None:
        with self._lock, self._db:
            self._db.executemany(f"insert into places ({FIELDS}) values ({','.join('?' * 11)})", rows)

    def finish(self, region: str, data_date: str, imported: str, boundary: str) -> None:
        with self._lock:
            self._db.executescript(INDEXES)
            count = self._db.execute("select count(*) from places where region = ?",
                                     (region,)).fetchone()[0]
            with self._db:
                self._db.execute("insert or replace into regions values (?, ?, ?, ?, ?)",
                                 (region, data_date, imported, count, boundary))

    def drop(self, region: str) -> None:
        with self._lock, self._db:
            self._db.execute("delete from places where region = ?", (region,))
            self._db.execute("delete from regions where name = ?", (region,))

    def regions(self) -> list[tuple[str, str, str, int]]:
        return self._query("select name, data_date, imported, count from regions order by name")

    def covers(self, point: tuple[float, float]) -> bool:
        return any(inside(point, parse_poly(boundary))
                   for boundary, in self._query("select boundary from regions"))

    def _select(self, where: str, values) -> list[Place]:
        columns = "kind, name, alt, brand, area, hours, iata, rank, lat, lon"
        return [Place(*row) for row in
                self._query(f"select {columns} from places where {where}", values)]

    def around(self, kinds: tuple[str, ...], centre, radius_km: float) -> list[Place]:
        south, north, west, east = _box(centre, radius_km)
        found = self._select(
            f"kind in ({','.join('?' * len(kinds))}) and lat between ? and ? "
            "and lon between ? and ?", (*kinds, south, north, west, east))
        return sorted((p for p in found if distance_km(centre, p.point) <= radius_km),
                      key=lambda p: distance_km(centre, p.point))

    def named(self, text: str, centre, limit: int = 2000) -> list[Place]:
        """Every word must appear in the name; nearest first. "Market City" matches "Marketcity"."""
        words = re.findall(r"\w+", text.lower())
        if not words:
            return []
        tries = [" ".join(f'"{w}"*' for w in words)]
        if len(words) > 1:  # one word written here, two there
            tries += [" ".join(f'"{w}"*' for w in [*words[:i], words[i] + words[i + 1],
                                                    *words[i + 2:]])
                      for i in range(len(words) - 1)]
        for match in tries:
            found = self._select(
                "id in (select rowid from names where names match ? limit 20000)", (match,))
            if found:
                return sorted(found, key=lambda p: distance_km(centre, p.point))[:limit]
        # one word written here, two there: compare the names with the spaces taken out
        flat = "".join(words)
        found = [p for p in self._select(
            "id in (select rowid from names where names match ? limit 20000)", (f'"{words[0]}"*',))
            if flat in re.sub(r"\W", "", f"{p.name} {p.alt}".lower())]
        return sorted(found, key=lambda p: distance_km(centre, p.point))[:limit]

    def area_of(self, place: Place) -> str:
        """Where to say it is."""
        if place.area:
            return place.area
        near = self.around(("place:suburb", "place:neighbourhood", "place:village",
                            "place:town"), place.point, 6)
        return near[0].name if near else ""
