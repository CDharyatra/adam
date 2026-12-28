"""Directions end to end on the made-up map: what is said and what gets opened."""

from adam_voice.capabilities import Context, Request, load
from adam_voice.places.saved import SavedPlaces
from adam_voice.store import Store
from adam_voice.tools import ToolCall
from test_places import HOME, Roads, index  # noqa: F401  (fixture)


def box(tmp_path, index, **request):
    opened = []
    context = Context(Store(tmp_path / "a.db"), places=index, router=Roads(), start=opened.append,
                      saved=SavedPlaces(tmp_path / "saved.json"),
                      apps={"notepad": {"open": "notepad.exe"}}, timeout=0.0)
    if request.get("device") == "phone":
        request.setdefault("perform", lambda order: {"status": "opened"})
    context.request = Request(**request)
    toolbox = load(context)
    run = lambda tool, /, **args: toolbox.run(ToolCall(tool, args))
    return run, context, opened


def test_a_phone_gets_a_link_with_coordinates_and_must_tap(tmp_path, index):
    orders = []
    run, context, opened = box(tmp_path, index, device="phone", location=HOME,
                               actions={"open_link"},
                               perform=lambda o: orders.append(o) or {"status": "opened"})
    said = run("maps_route", destination="the airport", stops="shell petrol pump")
    assert said.startswith("Going to Big International Airport, stopping at Shell East")
    assert "minutes extra" in said and said.endswith("It's open in Maps.")
    url = orders[0]["url"]
    assert "destination=10.300000%2C70.000000" in url and "waypoints=10.000000%2C70.050000" in url
    assert "petrol" not in url and opened == []


def test_follow_ups_change_and_remove_the_stop(tmp_path, index):
    run, context, opened = box(tmp_path, index, location=HOME)
    run("maps_route", destination="the airport", stops="petrol pump")
    first = opened[-1]
    assert "stopping at" in run("change_stop") and opened[-1] != first
    assert "Shell" in run("change_stop", want="Shell")
    assert "State Bank" in run("add_stop", place="an ATM")
    assert "State Bank" not in run("remove_stop")
    assert "&origin=10.000000%2C70.000000" in opened[-1]


def test_no_location_asks_and_home_is_the_stated_fallback(tmp_path, index):
    run, context, opened = box(tmp_path, index, device="phone")
    assert "can't get your phone's location" in run("maps_route", destination="the airport")
    context.saved.set("home", HOME, "home")
    assert "saved home" in run("maps_route", destination="the airport")


def test_outside_the_data_and_nothing_found_are_said_not_guessed(tmp_path, index):
    run, context, opened = box(tmp_path, index, device="phone", location=(28.6, 77.2))
    assert "outside the map data" in run("maps_route", destination="the airport")
    context.request.location = HOME
    assert "found no" in run("maps_route", destination="a pharmacy")
    assert opened == []


def test_two_airports_are_asked_about_and_answered_by_number(tmp_path, index):
    index.add([("test", "aerodrome", "Second International Airport", "Second International Airport",
                "", "", "", "SEC", 6, 9.7, 70.0)])
    run, context, _ = box(tmp_path, index, device="phone", location=HOME)
    assert run("maps_route", destination="airport").startswith("Which airport do you mean: 1,")
    assert "Going to" in run("choose_place", number=2)


def test_home_is_asked_for_once_then_used(tmp_path, index):
    run, _, _ = box(tmp_path, index, device="phone", location=HOME)
    assert "Where is your home?" in run("maps_route", destination="home")
    assert run("save_place", name="home") == "Saved your current location as your home."
    assert "Going to home" in run("maps_route", destination="home")


def test_an_action_said_into_the_phone_goes_to_the_named_device(tmp_path, index):
    run, context, opened = box(tmp_path, index, device="phone", words="open notepad",
                               perform=None)
    assert "can't send that to your phone" in run("open", name="notepad") and opened == []
    context.request.words = "open notepad on my laptop"
    run("open", name="notepad")
    assert opened == ["notepad.exe"]
