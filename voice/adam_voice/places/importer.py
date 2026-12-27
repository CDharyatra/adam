"""Read an OpenStreetMap extract into the place index, keeping only places."""

from __future__ import annotations

from pathlib import Path

import osmium

from .index import PlaceIndex

KEYS = ("aeroway", "railway", "amenity", "shop", "tourism", "place", "historic", "leisure",
        "office")
# kept even without a name, because "the nearest one" is still an answer
UNNAMED = {"fuel", "atm", "pharmacy", "toilets", "parking", "charging_station", "police",
           "hospital"}
SETTLEMENTS = {"city", "town", "village", "suburb", "neighbourhood", "locality"}


def classify(tags) -> str:
    """One kind per object, or "" for what Adam has no use for."""
    if tags.get("aeroway") == "aerodrome":
        return "aerodrome"
    if tags.get("railway") in ("station", "halt"):
        return "metro" if tags.get("station") in ("subway", "light_rail") else "station"
    if value := tags.get("amenity"):
        return value
    if value := tags.get("shop"):
        return "mall" if value == "mall" else f"shop:{value}"
    if value := tags.get("tourism"):
        return value
    if (value := tags.get("place")) in SETTLEMENTS:
        return f"place:{value}"
    return tags.get("historic") or tags.get("leisure") or tags.get("office") or ""


def row(region: str, tags, lat: float, lon: float) -> tuple | None:
    kind = classify(tags)
    name = tags.get("name:en") or tags.get("name") or ""
    brand = tags.get("brand:en") or tags.get("brand") or tags.get("operator") or ""
    if not kind or not (name or brand or kind in UNNAMED):
        return None
    if kind == "aerodrome" and ("military" in tags or tags.get("landuse") == "military"
                                or tags.get("aerodrome:type") in ("military", "private")
                                or tags.get("aerodrome") == "private"):
        kind = "airfield"  # no passenger flights to drive someone to
    alt = " ; ".join(dict.fromkeys(tags.get(k) for k in (
        "name", "alt_name", "old_name", "short_name", "official_name", "brand") if tags.get(k)))
    area = ", ".join(tags.get(k) for k in ("addr:street", "addr:suburb", "addr:city")
                     if tags.get(k))
    rank = (("wikidata" in tags) * 2 + ("wikipedia" in tags) + ("iata" in tags)
            + 3 * ("international" in name.lower() or tags.get("aerodrome") == "international"
                   or tags.get("aerodrome:type") == "international"))
    return (region, kind, name, alt, brand, area, tags.get("opening_hours") or "",
            tags.get("iata") or "", rank, round(lat, 6), round(lon, 6))


def _centre(area) -> tuple[float, float] | None:
    for ring in area.outer_rings():
        points = [(n.lat, n.lon) for n in ring if n.location.valid()]
        if points:
            return (sum(p[0] for p in points) / len(points),
                    sum(p[1] for p in points) / len(points))
    return None


def import_extract(extract: Path, region: str, index: PlaceIndex, progress=lambda n: None) -> None:
    cache = Path(extract).with_suffix(".nodes")  # node positions on disk, to spare memory
    wanted = osmium.filter.KeyFilter(*KEYS)
    processor = (osmium.FileProcessor(str(extract))
                 .with_locations(f"sparse_file_array,{cache}")
                 .with_areas(wanted)
                 .with_filter(osmium.filter.KeyFilter(*KEYS)))
    rows, total = [], 0
    for obj in processor:
        if obj.is_node():
            point = (obj.location.lat, obj.location.lon) if obj.location.valid() else None
        elif obj.is_area():
            point = _centre(obj)
        else:
            continue  # closed ways and multipolygons arrive again as areas
        if point and (made := row(region, obj.tags, *point)):
            rows.append(made)
        if len(rows) >= 50000:
            index.add(rows)
            total += len(rows)
            rows = []
            progress(total)
    index.add(rows)
    progress(total + len(rows))
    del processor
    cache.unlink(missing_ok=True)
