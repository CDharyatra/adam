"""Turn what the user called a place into one real place from the index.

Nothing here knows any city. Everything is searched around a point: the user's
location, or a place they named.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .index import Place, PlaceIndex, distance_km

# what people call a kind of place -> kinds in the index. Longer phrases first.
CATEGORIES = {
    "petrol pump": ("fuel",), "petrol station": ("fuel",), "petrol bunk": ("fuel",),
    "gas station": ("fuel",), "fuel station": ("fuel",), "charging station": ("charging_station",),
    "atm": ("atm",), "cash machine": ("atm",), "bank": ("bank",),
    "coffee shop": ("cafe",), "cafe": ("cafe",), "coffee": ("cafe",),
    "restaurant": ("restaurant",), "fast food": ("fast_food",),
    "pharmacy": ("pharmacy",), "chemist": ("pharmacy",), "medical store": ("pharmacy",),
    "hospital": ("hospital",), "police station": ("police",), "toilet": ("toilets",),
    "restroom": ("toilets",), "washroom": ("toilets",), "parking": ("parking",),
    "supermarket": ("shop:supermarket",), "grocery": ("shop:supermarket", "shop:convenience"),
    "bakery": ("shop:bakery",), "mall": ("mall",), "hotel": ("hotel",),
    "bus stand": ("bus_station",), "bus station": ("bus_station",),
    "metro station": ("metro",), "metro": ("metro",),
}
# brand asked for -> what the data may call it
BRANDS = {"shell": ("shell",), "indian oil": ("indian oil", "indianoil", "iocl"),
          "bharat petroleum": ("bharat petroleum", "bpcl"), "bpcl": ("bharat petroleum", "bpcl"),
          "hindustan petroleum": ("hindustan petroleum", "hpcl", "hp "),
          "hp": ("hindustan petroleum", "hpcl", "hp "), "nayara": ("nayara", "essar")}
PERSONAL = {"home": "home", "my home": "home", "my house": "home", "house": "home",
            "office": "office", "my office": "office", "work": "office", "my work": "office"}
_LEAD = re.compile(r"^(to |the |a |an |some |my |any |nearest |closest |nearby )+")
_NEAR = re.compile(r"\s+(?:near|around|next to|close to)\s+(?!me\b|here\b)(.+)$")
_HERE = re.compile(r"\s+(?:near|around|close to|nearest to|closest to)\s*(?:me|here)$|\s+nearby$")


@dataclass
class Found:
    place: Place
    why: str
    others: list = field(default_factory=list)
    extra: float | None = None  # minutes added, only when actually calculated


@dataclass
class Ask:
    options: list  # two or three places
    about: str


@dataclass
class Missing:
    message: str


@dataclass(frozen=True)
class Query:
    words: str  # without fillers and "near ..."
    kinds: tuple = ()
    brand: tuple = ()
    near: str = ""  # a place named to search around
    here: bool = False  # "nearest to me"


def parse(text: str) -> Query:
    said = re.sub(r"[^\w\s']", " ", text.lower()).strip()
    here = bool(_HERE.search(said))
    said = _HERE.sub("", said)
    near = ""
    if match := _NEAR.search(said):
        near, said = _LEAD.sub("", match[1]), said[:match.start()]
    if said.startswith(("nearest ", "closest ")):
        here = True
    words = _LEAD.sub("", " ".join(said.split()))
    brand = next((v for k, v in BRANDS.items() if re.search(rf"\b{k}\b", words)), ())
    for phrase, kinds in CATEGORIES.items():
        if re.fullmatch(rf"(?:.*\s)?{phrase}s?", words):
            before = words[: words.rfind(phrase)].strip()
            # "a shell petrol pump" is a category; "Apollo hospital" is a name
            if not before or brand or before in ("good", "public", "24 hour"):
                return Query(words, kinds, brand, near, here)
    if brand and words.split()[0] in BRANDS:
        return Query(words, ("fuel",), brand, near, here)
    return Query(words, near=near, here=here)


def branded(place: Place, brand: tuple) -> bool:
    text = f"{place.brand} {place.name} {place.alt} ".lower()
    return not brand or any(b in text for b in brand)


def label(index: PlaceIndex, place: Place) -> str:
    """How Adam says it."""
    name = place.name or place.brand
    if name and place.kind not in ("fuel", "atm", "pharmacy"):
        return name
    area = index.area_of(place)
    name = name or f"an unnamed {({'fuel': 'petrol pump'}.get(place.kind, place.kind))}"
    return f"{name}, {area}" if area else name


class Resolver:
    def __init__(self, index: PlaceIndex):
        self.index = index

    def resolve(self, text: str, origin, exclude=()) -> Found | Ask | Missing:
        query = parse(text)
        if query.near:
            anchor = self.named(query.near, origin)
            if not isinstance(anchor, Found):
                return anchor
            origin = anchor.place.point
        if "airport" in query.words.split():
            return self.airport(query.words, origin)
        if re.search(r"\b(railway|train) station\b", query.words):
            return self.station(query.words, origin)
        if query.kinds:
            found = self.category(query, origin, exclude)
            if not found:
                return Missing(f"I found no {query.words} within 100 kilometres.")
            why = (f"nearest of {len(found)} found"
                   + (f", matching {query.brand[0]}" if query.brand else ""))
            return Found(found[0], why, found[1:4])
        return self.named(query.words, origin)

    def category(self, query: Query, origin, exclude=()) -> list[Place]:
        for radius in (3, 10, 30, 100):
            found = [p for p in self.index.around(query.kinds, origin, radius)
                     if branded(p, query.brand) and p.point not in exclude]
            if found:
                return found
        return []

    def named(self, words: str, origin) -> Found | Missing:
        matches = self.index.named(words, origin)
        if not matches:
            return Missing(f"I couldn't find {words} in my map data.")
        flat = re.sub(r"\W", "", words.lower())

        def closeness(p: Place) -> int:
            names = [re.sub(r"\W", "", n.lower()) for n in [p.name, *p.alt.split(" ; ")]]
            if flat in names:
                return 0
            return 1 if any(n.startswith(flat) for n in names) else 2

        # the name as said, then the well-known one, then the nearest
        matches.sort(key=lambda p: (closeness(p), p.rank < 2, distance_km(origin, p.point)))
        best = matches[0]
        why = ("name matches, well known" if best.rank >= 2 else "name matches") + (
            f", {distance_km(origin, best.point):.0f} km away")
        return Found(best, why, matches[1:4])

    def airport(self, words: str, origin) -> Found | Ask | Missing:
        which = " ".join(w for w in words.split() if w not in ("airport", "international"))
        if which:
            named = [p for p in self.index.named(which, origin)
                     if p.kind in ("aerodrome", "airfield")]
            if named:
                named.sort(key=lambda p: (p.kind != "aerodrome", not p.iata, -p.rank))
                return Found(named[0], f"the airport called {which}", named[1:4])
            city = self.named(which, origin)
            if not isinstance(city, Found):
                return city
            origin = city.place.point
        found = []
        for radius in (60, 150, 400, 900):
            found = [p for p in self.index.around(("aerodrome",), origin, radius) if p.iata]
            if found:
                break
        if not found:
            return Missing("I found no airport with passenger flights.")
        nearest = distance_km(origin, found[0].point)
        big = [p for p in found if p.rank >= 3
               and distance_km(origin, p.point) <= max(2 * nearest, 45)]
        pool = big or found
        first = distance_km(origin, pool[0].point)
        rivals = [p for p in pool[1:] if p.rank >= 3 and distance_km(origin, p.point) <= 1.3 * first + 5]
        if big and rivals:
            return Ask([pool[0], *rivals][:3], "airport")
        why = (("international airport" if big else "nearest airport with a passenger code")
               + f" ({pool[0].iata}), {first:.0f} km away")
        return Found(pool[0], why, [p for p in found if p != pool[0]][:3])

    def station(self, words: str, origin) -> Found | Ask | Missing:
        which = re.sub(r"\b(railway|train|station)\b", "", words).strip()
        if which:
            named = [p for p in self.index.named(which, origin) if p.kind == "station"]
            if named:
                return Found(named[0], f"the station called {which}", named[1:4])
        found = []
        for radius in (15, 40, 120):
            found = self.index.around(("station",), origin, radius)
            if found:
                break
        if not found:
            return Missing("I found no railway station nearby.")
        cities = [c.name.lower() for c in self.index.around(("place:city",), origin, 40)[:2]]

        def score(p: Place) -> int:
            names = f"{p.name} {p.alt}".lower()
            return (p.rank + 3 * bool(re.search(r"\b(central|terminus|terminal)\b", names))
                    + 2 * bool(re.search(r"\b(junction|city|main)\b", names))
                    + 3 * any(city in names for city in cities))

        ranked = sorted(found, key=lambda p: (-score(p), distance_km(origin, p.point)))
        close = [p for p in ranked if score(p) >= score(ranked[0]) - 1]
        if len(close) > 1:
            return Ask(close[:3], "station")
        return Found(ranked[0], f"main station (score {score(ranked[0])} from the map data), "
                     f"{distance_km(origin, ranked[0].point):.0f} km away", ranked[1:4])


# ---- stops on the way

def is_closed(hours: str, minute_of_day: int) -> bool:
    """Only the plain "HH:MM-HH:MM" form is judged; anything else counts as unknown."""
    match = re.fullmatch(r"(?:Mo-Su )?(\d\d):(\d\d)-(\d\d):(\d\d)", hours.strip())
    if not match:
        return False
    start, end = int(match[1]) * 60 + int(match[2]), int(match[3]) * 60 + int(match[4])
    if start <= end:
        return not start <= minute_of_day < end
    return end <= minute_of_day < start


def on_the_way(index: PlaceIndex, query: Query, origin, destination, router=None,
               exclude=(), minute_of_day: int = 720) -> Found | Missing:
    """The stop adding the least travel, and among near-equals the one reached soonest."""
    direct = distance_km(origin, destination)
    middle = ((origin[0] + destination[0]) / 2, (origin[1] + destination[1]) / 2)
    found = [p for p in index.around(query.kinds, middle, direct / 2 + 8)
             if branded(p, query.brand) and p.point not in exclude
             and not is_closed(p.hours, minute_of_day)]
    if not found:
        return Missing(f"I found no {query.words} on the way.")

    def extra_km(p: Place) -> float:
        return distance_km(origin, p.point) + distance_km(p.point, destination) - direct

    short = sorted(found, key=lambda p: extra_km(p) + 0.05 * distance_km(origin, p.point))[:15]
    base = router.minutes([origin, destination]) if router else None
    if base is not None:
        timed = []
        for p in short:
            total = router.minutes([origin, p.point, destination])
            first = router.minutes([origin, p.point])
            if total is not None and first is not None:
                timed.append((max(total - base, 0), first, p))
        if timed:
            least = min(t[0] for t in timed)
            near = sorted((t for t in timed if t[0] <= least + 2), key=lambda t: t[1])
            extra, first, best = near[0]
            others = [p for _, _, p in sorted(timed, key=lambda t: t[0]) if p != best][:3]
            return Found(best, f"adds {extra:.0f} min, reached after {first:.0f} min", others, extra)
    best = short[0]
    return Found(best, f"about {extra_km(best):.1f} km out of the way in a straight line",
                 short[1:4])
