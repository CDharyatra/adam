"""Place search on a small made-up map, so the rules are tested apart from the data."""

import pytest

from adam_voice.places.index import PlaceIndex, distance_km, inside, parse_poly
from adam_voice.places.resolve import (Ask, Found, Missing, Resolver, is_closed, on_the_way, parse)

HOME = (10.0, 70.0)


def place(kind, name, lat, lon, brand="", iata="", rank=0, alt="", hours=""):
    return ("test", kind, name, alt or name, brand, "", hours, iata, rank, lat, lon)


@pytest.fixture
def index(tmp_path):
    index = PlaceIndex(tmp_path / "places.db")
    index.add([
        place("fuel", "Near Pump", 10.001, 70.0, brand="Indian Oil"),
        place("fuel", "Shell East", 10.0, 70.05, brand="Shell"),
        place("fuel", "Wrong Way Pump", 9.97, 70.0, brand="Shell"),
        place("fuel", "Airport Road Pump", 10.1, 70.001, brand="Nayara"),
        place("aerodrome", "Strip", 10.02, 70.0),  # no passenger code
        place("airfield", "Air Force Base", 10.03, 70.0, iata="XXA"),
        place("aerodrome", "Big International Airport", 10.3, 70.0, iata="BIG", rank=6),
        place("station", "Halt Road", 10.01, 70.01),
        place("station", "Testville Central", 10.05, 70.0, rank=2),
        place("place:city", "Testville", 10.0, 70.0),
        place("atm", "", 10.051, 70.0, brand="State Bank"),
        place("mall", "Phoenix Market City", 10.08, 70.02),
    ])
    index.finish("test", "2026-12-01", "2026-12-27", "x\n1\n 69 9\n 71 9\n 71 11\n 69 11\nEND\nEND\n")
    return index


def test_the_airport_is_the_passenger_one_not_the_nearest_airfield(index):
    found = Resolver(index).resolve("the airport", HOME)
    assert found.place.name == "Big International Airport" and "BIG" in found.why


def test_the_railway_station_is_the_main_one(index):
    assert Resolver(index).resolve("the railway station", HOME).place.name == "Testville Central"


def test_nearest_category_and_brand(index):
    resolver = Resolver(index)
    assert resolver.resolve("nearest petrol pump", HOME).place.name == "Near Pump"
    assert resolver.resolve("a Shell pump", HOME).place.name == "Wrong Way Pump"  # nearest Shell


def test_a_named_place_written_differently_and_near_another(index):
    resolver = Resolver(index)
    assert resolver.resolve("Phoenix Marketcity", HOME).place.name == "Phoenix Market City"
    assert resolver.resolve("an ATM near Testville Central", HOME).place.brand == "State Bank"


def test_a_stop_is_on_the_way_not_merely_close(index):
    airport = (10.3, 70.0)
    found = on_the_way(index, parse("shell pump"), HOME, airport)
    assert found.place.name == "Wrong Way Pump" or found.place.name == "Shell East"
    plain = on_the_way(index, parse("petrol pump"), HOME, airport)
    assert plain.place.name in ("Near Pump", "Airport Road Pump") and "straight line" in plain.why


class Roads:
    """Driving time: straight distance, with a long loop to reach southern places."""

    def minutes(self, points):
        total = sum(distance_km(a, b) for a, b in zip(points, points[1:]))
        return total + (30 if any(p[0] < 9.99 for p in points) else 0)


def test_road_time_decides_and_is_reported(index):
    found = on_the_way(index, parse("shell pump"), HOME, (10.3, 70.0), Roads())
    assert found.place.name == "Shell East" and "adds" in found.why


def test_no_results_and_two_airports(index):
    resolver = Resolver(index)
    assert isinstance(resolver.resolve("a pharmacy", HOME), Missing)
    assert isinstance(resolver.resolve("Nowhere Towers", HOME), Missing)
    index.add([place("aerodrome", "Second International Airport", 9.7, 70.0, iata="SEC", rank=6)])
    assert isinstance(resolver.resolve("the airport", HOME), Ask)


def test_closed_places_are_skipped_only_when_hours_are_plain():
    assert is_closed("06:00-22:00", 23 * 60) and not is_closed("06:00-22:00", 12 * 60)
    assert not is_closed("24/7", 0) and not is_closed("Mo-Sa 09:00-17:00; Su off", 0)


def test_coverage_uses_the_downloaded_boundary(index):
    assert index.covers(HOME) and not index.covers((28.0, 77.0))
    square = parse_poly("a\n1\n 0 0\n 2 0\n 2 2\n 0 2\nEND\nEND\n")
    assert inside((1, 1), square) and not inside((3, 3), square)
