"""Directions with stops, as a Google Maps link. The current route can be extended."""

from __future__ import annotations

from urllib.parse import quote_plus

from ..tools import Action, Capability, Said

MAX_STOPS = 9  # the limit of Maps links


def capabilities(context) -> list[Capability]:
    route = {"destination": "", "stops": []}

    def show(destination: str, stops: list[str]) -> str | Action:
        if len(stops) > MAX_STOPS:
            return Said("Maps allows only nine stops.", ok=False)
        url = f"https://www.google.com/maps/dir/?api=1&destination={quote_plus(destination)}"
        if stops:
            url += "&waypoints=" + "%7C".join(quote_plus(s) for s in stops)
        via = f", stopping at {' and '.join(stops)}" if stops else ""
        said = f"I opened directions to {destination}{via}."

        def open_it() -> None:
            context.start(url)
            route.update(destination=destination, stops=stops)

        return Action(destination, open_it, said, said, content="; ".join(stops))

    def maps_route(destination: str, stops: str = "") -> str | Action:
        if not destination.strip():
            return Said("Where to?", ok=False)
        return show(destination.strip(), [s.strip() for s in stops.split(";") if s.strip()])

    def add_stop(place: str) -> str | Action:
        if not route["destination"]:
            return Said("Where are you heading first?", ok=False)
        return show(route["destination"], [*route["stops"], place.strip()])

    text = {"type": "string"}
    return [
        Capability("maps_route", "Show directions on a map.", maps_route,
                   {"destination": text, "stops": {
                       **text, "description": "places to stop on the way, separated by ;"}},
                   ("destination",)),
        Capability("add_stop", "Add a stop to the route already shown.", add_stop,
                   {"place": text}, ("place",)),
    ]
