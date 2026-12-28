"""Directions to real places, with stops. Shared by every device; only the opening differs."""

from __future__ import annotations

import re
from urllib.parse import quote

from ..places.index import distance_km
from ..places.resolve import Ask, Found, Missing, Resolver, label, on_the_way, parse
from ..tools import BEHIND, Action, Capability, Said, Status

MAX_STOPS = 3  # what Maps links take in a phone browser; nine elsewhere


_LEAD = r"(?:(?:can|could|would) you )?(?:please )?(?:(?:now|then|and) )?"
_SEARCH = re.compile(_LEAD + r"(?:search|look|find)(?: for)? (?P<query>.+?)[\s.!?]*",
                     re.IGNORECASE)
_ON_MAPS = re.compile(
    _LEAD + r"(?:search|look|find)(?: for)? (?P<query>.+?) (?:on|in) (?:google )?maps[\s.!?]*",
    re.IGNORECASE)


class Refused(Exception):
    """Something to say instead of showing a route."""


def capabilities(context) -> list[Capability]:
    routes: dict[str, dict] = {}  # per device: destination, stops
    pending: dict[str, object] = {}  # per device: what a number answers

    def origin() -> tuple[tuple[float, float], str]:
        if context.places is None:
            raise Refused("The map data isn't ready on the laptop yet.")
        request, note = context.request, ""
        point = request.location
        if point is None or (request.accuracy or 0) > 2000:
            home = context.saved.get("home") if context.saved else None
            if home is None:
                raise Refused("I can't get your phone's location yet. Tell me to save your home."
                              if request.device == "phone" else
                              "I don't know where you are. Turn on location, "
                              "or tell me to save your home.")
            point, note = home["point"], " I used your saved home as the start."
        if not context.places.covers(point):
            raise Refused("You're outside the map data I have. On the laptop, run "
                          "python -m adam_voice.places add, followed by the region.")
        return point, note

    def stop_names(stops) -> str:
        return " and ".join(s["name"] for s in stops)

    def pick(text: str, start, destination=None, exclude=()) -> dict:
        """One place for what was said; raises Refused with a question or a failure."""
        index, query = context.places, parse(text)
        key = text.strip().lower().removeprefix("my ")
        if key in ("home", "office", "work"):
            key = "office" if key == "work" else key
            saved = context.saved.get(key) if context.saved else None
            if not saved:
                raise Refused(f"Where is your {key}? Say: save my {key} as, and the place. "
                              "Or: save this as my home.")
            return {"name": key, "point": tuple(saved["point"]), "said": text, "extra": None}
        if destination and query.kinds and not query.near and not query.here:
            minute = context.now().hour * 60 + context.now().minute
            found = on_the_way(index, query, start, destination["point"], context.router,
                               exclude, minute)
        else:
            anchor = destination["point"] if destination and query.near in (
                "the destination", destination["said"].lower()) else start
            found = Resolver(index).resolve(text, anchor, exclude)
        if isinstance(found, Missing):
            raise Refused(found.message)
        if isinstance(found, Ask):
            options = [{"name": label(index, p), "point": p.point, "said": text, "extra": None}
                       for p in found.options]
            pending[context.request.device] = options
            names = ", ".join(f"{i}, {o['name']}" for i, o in enumerate(options, 1))
            raise AskUser(f"Which {found.about} do you mean: {names}?")
        print(f"\n  place: {text!r} -> {label(index, found.place)} "
              f"({found.place.lat:.5f}, {found.place.lon:.5f}): {found.why}")
        return {"name": label(index, found.place), "point": found.place.point, "said": text,
                "extra": found.extra}

    class AskUser(Refused):
        pass

    def open_route(destination: dict, stops: list, start, note: str) -> Action:
        where = lambda p: quote(f"{p[0]:.6f},{p[1]:.6f}")
        url = (f"https://www.google.com/maps/dir/?api=1&destination={where(destination['point'])}"
               "&travelmode=driving")
        if stops:
            url += "&waypoints=" + "%7C".join(where(s["point"]) for s in stops)
        km = distance_km(start, destination["point"])
        said = f"Going to {destination['name']}"
        if km > 100:
            said += f", about {km:.0f} kilometres away"
        if stops:
            said += f", stopping at {stop_names(stops)}"
            extras = [s["extra"] for s in stops if s["extra"] is not None]
            if len(extras) == len(stops) == 1:
                said += f", about {max(extras[0], 1):.0f} minutes extra"
        said += "." + note
        context.state.mention(
            "link", f"https://www.google.com/maps/search/?api=1&query={where(destination['point'])}")
        request, device = context.request, context.request.device
        content = " | ".join(f"{p['name']} @ {p['point'][0]:.5f},{p['point'][1]:.5f}"
                             for p in [*stops, destination])

        def show() -> None:
            routes[device] = {"destination": destination, "stops": stops}
            context.start(url + f"&origin={where(start)}")

        if request.target == "phone" and device == "phone":
            return on_phone(destination, stops, url, said, content)
        return Action(destination["name"], show, said, said, content=content,
                      verify=lambda: context.show({"active": "Google Maps"}),
                      behind=f"{said} {BEHIND}")

    def on_phone(destination: dict, stops: list, url: str, said: str, content: str) -> Action:
        """The phone opens the route itself; its own location is the start."""
        request, answer = context.request, {}
        if request.perform is None:
            raise Refused("I can't reach your phone from here.")

        def send() -> None:
            routes[request.device] = {"destination": destination, "stops": stops}
            order = {"action": "open_link", "name": "maps", "url": url}
            answer.update(request.perform(order) or {})

        def report() -> Said:
            status = answer.get("status")
            if status == "opened":
                return Said(f"{said} It's open in Maps.")
            if status == "launched":
                return Said(f"{said} I sent it to Maps, though I can't see your screen to check.")
            if status == "background":
                return Said("Android won't let me open Maps from the background. Open Adam and "
                            "allow it to appear on top.", ok=False)
            return Said("I couldn't open Maps on your phone.", ok=False)

        return Action(destination["name"], send, said,
                      "I sent the route to your phone, but it didn't say whether it opened.",
                      content=content, device="phone", report=report,
                      verify=lambda: Status.DONE if answer else Status.UNCONFIRMED)

    def search_maps(query: str) -> "Said | Action":
        """Maps' own search, for "coffee" rather than one place. Needs no map data here."""
        request, answer = context.request, {}
        url = f"https://www.google.com/maps/search/?api=1&query={quote(query)}"
        context.state.mention("link", url)
        done = f"Searching Maps for {query}."
        if request.target != "phone" or request.device != "phone":
            return Action("maps", lambda: context.start(url), done, done, content=query,
                          verify=lambda: context.show({"active": "Google Maps"}))
        if request.perform is None or request.cannot("open_link"):
            return Said("The app can't open maps on your phone yet.", ok=False)

        def report() -> Said:
            if answer.get("status") in ("opened", "launched"):
                return Said(done)
            return Said("I couldn't open Maps on your phone.", ok=False)

        order = {"action": "open_link", "name": "maps", "url": url}
        return Action("maps", lambda: answer.update(request.perform(order) or {}), done, done,
                      content=query, device="phone", report=report,
                      verify=lambda: Status.DONE if answer else Status.UNCONFIRMED)

    def asked_search(said: str) -> list[dict]:
        words = said.strip()
        if found := _ON_MAPS.fullmatch(words):
            return [{"query": found["query"]}]
        app = context.state.app()
        if app and "maps" in app[0] and (found := _SEARCH.fullmatch(words)):
            return [{"query": found["query"]}]
        return []

    def guarded(work):
        def run(*args, **kwargs):
            try:
                if context.request.cannot("open_link"):
                    raise Refused("The app can't open maps on your phone yet.")
                return work(*args, **kwargs)
            except Refused as e:
                return Said(str(e), ok=False)
        return run

    def current() -> dict:
        route = routes.get(context.request.device)
        if not route:
            raise Refused("There's no route yet. Where are you heading?")
        return route

    def maps_route(destination: str, stops: str = "") -> Action:
        start, note = origin()
        end = pick(destination, start)
        chosen = [pick(s.strip(), start, end) for s in stops.split(";") if s.strip()]
        if len(chosen) > MAX_STOPS:
            raise Refused("Maps on a phone takes three stops at most.")
        return open_route(end, chosen, start, note)

    def add_stop(place: str) -> Action:
        start, note = origin()
        if context.request.device not in routes:  # "nearest petrol pump", with no route
            return open_route(pick(place, start), [], start, note)
        route = current()
        if len(route["stops"]) >= MAX_STOPS:
            raise Refused("Maps on a phone takes three stops at most.")
        stop = pick(place, start, route["destination"],
                    tuple(s["point"] for s in route["stops"]))
        return open_route(route["destination"], [*route["stops"], stop], start, note)

    def change_stop(want: str = "") -> Action:
        start, note = origin()
        route = current()
        if not route["stops"]:
            raise Refused("There's no stop to change.")
        old = route["stops"][-1]
        text = old["said"]
        if want and parse(want).kinds:
            text = want
        elif want and parse(want).brand:
            text = f"{want} {parse(old['said']).words}"
        stop = pick(text, start, route["destination"], (old["point"],))
        return open_route(route["destination"], [*route["stops"][:-1], stop], start, note)

    def remove_stop() -> Action:
        start, note = origin()
        route = current()
        if not route["stops"]:
            raise Refused("There's no stop to remove.")
        return open_route(route["destination"], route["stops"][:-1], start, note)

    def choose_place(number: int) -> Action:
        start, note = origin()
        options = pending.get(context.request.device)
        if not options or not 1 <= number <= len(options):
            raise Refused("I'm not waiting for a choice.")
        del pending[context.request.device]
        return open_route(options[number - 1], [], start, note)

    def save_place(name: str, place: str = "") -> Action:
        name = name.lower().removeprefix("my ")
        if context.saved is None:
            raise Refused("I can't save places.")
        if place.lower().strip() in ("", "this", "here", "current location"):
            if context.request.location is None:
                raise Refused("I don't know where you are, so tell me the place.")
            chosen = {"name": "your current location", "point": context.request.location}
        else:
            chosen = pick(place, origin()[0])
        said = f"Saved {chosen['name']} as your {name}."
        return Action(name, lambda: context.saved.set(name, chosen["point"], chosen["name"]),
                      said, said, verify=lambda: Status.DONE if context.saved.get(name)
                      else Status.FAILED, content=f"{chosen['name']} @ {chosen['point']}")

    text, number = {"type": "string"}, {"type": "integer"}
    return [
        Capability("search_maps", "Search Google Maps for a kind of place, such as coffee.",
                   search_maps, {"query": text}, ("query",), intercept=asked_search,
                   devices=("laptop", "phone"), verbs=r"\b(search|find|look|show)\b"),
        Capability("maps_route", "Directions to a place, with optional stops on the way. Pass "
                   "the user's own words for each place.", guarded(maps_route),
                   {"destination": text, "stops": {
                       **text, "description": "places to stop on the way, separated by ;"}},
                   ("destination",), devices=("laptop", "phone")),
        Capability("add_stop", "Add a stop to the current route, or go to the nearest one.",
                   guarded(add_stop), {"place": text}, ("place",), devices=("laptop", "phone")),
        Capability("change_stop", "Pick a different place for the last stop.",
                   guarded(change_stop), {"want": {**text, "description": "brand or kind asked for"}},
                   devices=("laptop", "phone")),
        Capability("remove_stop", "Remove the last stop from the route.", guarded(remove_stop),
                   devices=("laptop", "phone")),
        Capability("choose_place", "Answer a which-one question about places by its number.",
                   guarded(choose_place), {"number": number}, ("number",),
                   devices=("laptop", "phone")),
        Capability("save_place", "Remember home or office. Leave place empty for where the user "
                   "is now.", guarded(save_place), {"name": {**text, "enum": ["home", "office"]},
                                                    "place": text}, ("name",),
                   devices=("laptop", "phone"),
                   verbs=r"\b(save|set|remember|mark)\b|\b(this is|is my)\b",
                   ask=lambda a: f"save that as your {a['name']}"),
    ]
