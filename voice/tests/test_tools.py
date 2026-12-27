from datetime import datetime, timedelta

import pytest

from adam_voice.actions import build_toolbox
from adam_voice.store import Store
from adam_voice.tools import Confirm, ToolCall

NOW = datetime(2026, 12, 27, 7, 0)


@pytest.fixture
def box(tmp_path):
    opened, keys = [], []
    clock = {"now": NOW}
    store = Store(tmp_path / "adam.db")
    toolbox = build_toolbox(store, {"spotify": "spotify:", "youtube": "https://youtube.com"},
                            now=lambda: clock["now"], start=opened.append, press=keys.append)
    toolbox.store, toolbox.opened, toolbox.keys, toolbox.clock = store, opened, keys, clock
    return toolbox


def run(box, tool, /, **arguments):
    return box.run(ToolCall(tool, arguments))


def test_timer_rings_once_after_its_time(box):
    assert run(box, "set_timer", minutes=10) == "Timer set for 10 minutes."
    assert box.store.due(NOW + timedelta(minutes=9)) == []
    assert box.store.due(NOW + timedelta(minutes=10)) == ["Your 10 minute timer is up."]
    assert box.store.due(NOW + timedelta(hours=1)) == []


def test_reminder_at_a_clock_time_already_passed_means_tomorrow(box):
    said = run(box, "set_timer", label="water the plants", at="06:30")
    assert said == "I'll remind you to water the plants tomorrow at 6:30 AM."
    assert box.store.due(NOW + timedelta(hours=1)) == []
    assert box.store.due(NOW + timedelta(days=1)) == ["Reminder: water the plants."]


def test_timer_without_a_time_asks_for_one(box):
    assert run(box, "set_timer") == "For how long, or at what time?"
    assert run(box, "set_timer", at="25:99") == "For how long, or at what time?"
    assert box.store.timers() == []


def test_timers_survive_a_restart(box, tmp_path):
    run(box, "set_timer", label="call mom", hours=1)
    assert Store(tmp_path / "adam.db").due(NOW + timedelta(hours=2)) == ["Reminder: call mom."]


def test_cancelling_asks_first_and_cancels_only_that_one(box):
    run(box, "set_timer", label="water the plants", hours=1)
    run(box, "set_timer", label="call mom", hours=2)
    ask = run(box, "cancel_timer", label="plants reminder")
    assert isinstance(ask, Confirm) and "water the plants" in ask.question
    assert len(box.store.timers()) == 2
    assert ask.do() == "Cancelled."
    assert [t[1] for t in box.store.timers()] == ["call mom"]
    assert run(box, "cancel_timer", label="dentist") == "I don't have a timer like that."


def test_notes_are_kept_read_back_and_deleted_after_asking(box):
    assert run(box, "recall_notes") == "You have no notes."
    assert run(box, "remember", text="My locker code is 4512.") == "I'll remember that."
    assert run(box, "recall_notes") == "You asked me to remember: My locker code is 4512."
    ask = run(box, "forget_note", about="locker code")
    assert isinstance(ask, Confirm) and box.store.notes()
    ask.do()
    assert box.store.notes() == []


def test_only_listed_apps_open(box):
    assert run(box, "open", name="spotify") == "Opening spotify."
    assert "can't" in run(box, "open", name="photoshop")
    assert box.opened == ["spotify:"]


def test_volume_and_media_keys(box):
    run(box, "media", action="volume_up")
    run(box, "media", action="pause")
    assert box.keys == [0xAF] * 5 + [0xB3]


@pytest.mark.parametrize("name,arguments", [
    ("format_disk", {}), ("set_timer", {"minutes": "10"}), ("set_timer", {"minutes": -5}),
    ("set_timer", {"minutes": True}), ("media", {"action": "explode"}), ("remember", {}),
    ("open", {"name": "spotify", "args": "--x"}), ("open", None),
])
def test_a_bad_call_does_nothing(box, name, arguments):
    assert box.run(ToolCall(name, arguments)) == "Sorry, I couldn't do that."
    assert box.opened == [] and box.keys == [] and box.store.timers() == []


def test_a_failure_is_reported_not_claimed(box):
    def broken(target):
        raise OSError("not installed")

    toolbox = build_toolbox(box.store, {"spotify": "spotify:"}, start=broken)
    assert toolbox.run(ToolCall("open", {"name": "spotify"})) == "Sorry, that didn't work."


def test_an_app_opens_only_if_the_user_named_it(box):
    call = ToolCall("open", {"name": "spotify"})
    assert box.run(call, "Open photoshop") == "I can only open: spotify, youtube."
    assert box.opened == []
    for said in ("open Spotify please", "open it again", "Can you open spot ify"):
        assert box.run(call, said) == "Opening spotify.", said
    assert box.run(ToolCall("open", {"name": "youtube"}), "open you tube") == "Opening youtube."


def test_a_timer_needs_a_time_the_user_actually_said(box):
    call = ToolCall("set_timer", {"hours": 1})
    for said in ("Set a timer", "Can you set a timer for me", "Remind me to call mom"):
        assert box.run(call, said) == "For how long, or at what time?", said
    assert box.store.timers() == []
    for said in ("for an hour", "set it for 1 hour", "in half an hour", "Five minutes", "at noon"):
        assert box.run(call, said) == "Timer set for 1 hour.", said
