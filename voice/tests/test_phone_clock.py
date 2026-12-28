"""Timers asked for on the phone are kept by the phone; laptop ones ring without voice mode."""

from datetime import datetime, timedelta

from adam_voice.capabilities import Context, Request, load
from adam_voice.handover import Floor, Heartbeat, ring
from adam_voice.store import Store
from adam_voice.tools import ToolCall

NOW = datetime(2026, 12, 28, 15, 0)


def box(tmp_path, status="sent", actions=frozenset({"clock"}), **request):
    orders = []
    context = Context(Store(tmp_path / "a.db"), now=lambda: NOW)
    context.request = Request("phone", actions=set(actions),
                              perform=lambda o: orders.append(o) or {"status": status}, **request)
    toolbox = load(context)
    return context, orders, lambda name, **a: toolbox.run(ToolCall(name, a))


def test_a_timer_goes_to_the_phones_clock(tmp_path):
    context, orders, run = box(tmp_path)
    assert run("set_timer", minutes=10) == "I asked your phone's clock for a 10 minute timer."
    assert orders == [{"action": "clock", "command": "timer", "seconds": 600, "name": ""}]
    assert context.store.timers() == []


def test_a_time_becomes_an_alarm(tmp_path):
    _, orders, run = box(tmp_path)
    assert run("set_timer", at="18:30", label="gym") == (
        "I asked your phone's clock for a 6:30 PM alarm to gym.")
    assert orders == [{"action": "clock", "command": "alarm", "hour": 18, "minute": 30,
                       "name": "gym"}]


def test_a_refusal_is_reported(tmp_path):
    _, _, run = box(tmp_path, status="background")
    assert "appear on top" in run("set_timer", minutes=1)


def test_an_old_app_keeps_it_on_the_laptop_and_says_so(tmp_path):
    context, orders, run = box(tmp_path, actions=frozenset())
    assert run("set_timer", minutes=10) == "Timer set for 10 minutes on your laptop."
    assert orders == [] and len(context.store.timers()) == 1


def test_on_my_laptop_stays_on_the_laptop(tmp_path):
    context, orders, run = box(tmp_path, words="set a timer on my laptop")
    run("set_timer", minutes=10)
    assert orders == [] and len(context.store.timers()) == 1


def test_listing_opens_the_phones_clock(tmp_path):
    _, orders, run = box(tmp_path)
    assert run("list_timers") == "I've opened the alarms on your phone."
    assert orders == [{"action": "clock", "command": "show_alarms"}]


def test_a_laptop_timer_rings_only_when_laptop_voice_is_not_there(tmp_path):
    store, said = Store(tmp_path / "a.db"), []
    store.add_timer("tea", NOW, "Your tea timer is up.")
    beat, floor = Heartbeat(tmp_path / "beat.json"), Floor(tmp_path / "floor.json")
    later = NOW + timedelta(seconds=1)
    beat.beat()
    ring(store, beat, floor, said.append, later)
    assert said == []
    (tmp_path / "beat.json").unlink()
    floor.take("phone")
    ring(store, beat, floor, said.append, later)
    assert said == []  # the laptop stays silent while the phone is talking
    floor.release("phone")
    ring(store, beat, floor, said.append, later)
    assert said == ["Your tea timer is up."]
