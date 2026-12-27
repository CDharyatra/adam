from datetime import datetime, timedelta

import pytest

from adam_voice.actionlog import ActionLog
from adam_voice.capabilities import Context, load
from adam_voice.store import Store
from adam_voice.tools import Action, Capability, Confirm, Status, ToolCall, Toolbox

NOW = datetime(2026, 12, 27, 7, 0)
APPS = {"spotify": {"open": "spotify:", "process": "Spotify.exe"},
        "youtube": {"open": "https://youtube.com", "window": "YouTube"},
        "file explorer": {"open": "explorer.exe"}}


def context(tmp_path, **extra):
    opened, keys, ran = [], [], []
    seen = {"titles": [], "processes": []}
    defaults = dict(store=Store(tmp_path / "adam.db"), apps=APPS, projects={"adam": str(tmp_path / "adam")},
                    now=lambda: NOW, start=opened.append, press=keys.append, run=ran.append,
                    titles=lambda: seen["titles"], processes=lambda: seen["processes"],
                    code="Code.exe", timeout=0.0)
    ctx = Context(**{**defaults, **extra})
    return ctx, opened, keys, ran, seen


@pytest.fixture
def box(tmp_path):
    ctx, opened, keys, ran, seen = context(tmp_path)
    log = ActionLog(tmp_path / "actions.jsonl")
    toolbox = load(ctx, log)
    toolbox.store, toolbox.opened, toolbox.keys = ctx.store, opened, keys
    toolbox.ran, toolbox.seen, toolbox.log = ran, seen, log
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
    box.seen["processes"] = ["Spotify.exe"]
    assert run(box, "open", name="spotify") == "Spotify is open."
    assert "can't" in run(box, "open", name="photoshop")
    assert box.opened == ["spotify:"]


def test_an_app_that_cannot_be_seen_is_not_called_open(box):
    assert run(box, "open", name="youtube") == "I asked Windows to open YouTube, but I can't see it yet."
    assert run(box, "open", name="file explorer") == "I asked Windows to open File Explorer."
    box.seen["titles"] = ["lofi - YouTube - Google Chrome"]
    assert run(box, "open", name="youtube") == "YouTube is open."


def test_volume_and_media_keys(box):
    run(box, "media", action="volume_up")
    assert run(box, "media", action="pause") == "I pressed play/pause."
    assert box.keys == [0xAF] * 5 + [0xB3]


@pytest.mark.parametrize("name,arguments", [
    ("format_disk", {}), ("set_timer", {"minutes": "10"}), ("set_timer", {"minutes": -5}),
    ("set_timer", {"minutes": True}), ("media", {"action": "explode"}), ("remember", {}),
    ("open", {"name": "spotify", "args": "--x"}), ("open", None),
])
def test_a_bad_call_does_nothing(box, name, arguments):
    assert box.run(ToolCall(name, arguments)) == "Sorry, I couldn't do that."
    assert box.opened == [] and box.keys == [] and box.store.timers() == []


def test_a_failure_is_reported_not_claimed(tmp_path):
    def broken(target):
        raise OSError("not installed")

    toolbox = load(context(tmp_path, start=broken)[0])
    said = toolbox.run(ToolCall("open", {"name": "spotify"}))
    assert said == "Sorry, that didn't work." and not said.ok


def test_an_app_opens_only_if_the_user_named_it(box):
    call = ToolCall("open", {"name": "spotify"})
    assert box.run(call, "Open photoshop") == "I can only open: spotify, youtube, file explorer."
    assert box.opened == []
    box.seen["processes"], box.seen["titles"] = ["Spotify.exe"], ["YouTube"]
    for said in ("open Spotify please", "open it again", "Can you open spot ify"):
        assert box.run(call, said) == "Spotify is open.", said
    assert box.run(ToolCall("open", {"name": "youtube"}), "open you tube") == "YouTube is open."


def test_a_timer_needs_a_time_the_user_actually_said(box):
    call = ToolCall("set_timer", {"hours": 1})
    for said in ("Set a timer", "Can you set a timer for me", "Remind me to call mom"):
        assert box.run(call, said) == "For how long, or at what time?", said
    assert box.store.timers() == []
    for said in ("for an hour", "set it for 1 hour", "in half an hour", "Five minutes", "at noon"):
        assert box.run(call, said) == "Timer set for 1 hour.", said


def test_a_timer_label_that_only_repeats_the_time_is_ignored(box):
    for label in ("One hour reminder", "five minutes", "10 minute alarm"):
        assert run(box, "set_timer", label=label, hours=1) == "Timer set for 1 hour.", label


def test_a_project_opens_in_vs_code_and_is_checked(box, tmp_path):
    assert "can't see" in run(box, "open_project", name="my Adam project")
    assert box.ran == [["Code.exe", str(tmp_path / "adam")]]
    box.seen["titles"] = ["README.md - adam - Visual Studio Code"]
    assert run(box, "open_project", name="adam") == "The adam project is open in VS Code."
    assert run(box, "open_project", name="secrets") == "I only know these projects: adam."


def test_route_with_stops_can_be_extended(box):
    assert run(box, "add_stop", place="pharmacy") == "Where are you heading first?"
    assert run(box, "maps_route", destination="the airport", stops="petrol pump") == (
        "I opened directions to the airport, stopping at petrol pump.")
    assert run(box, "add_stop", place="a pharmacy") == (
        "I opened directions to the airport, stopping at petrol pump and a pharmacy.")
    assert box.opened[-1] == ("https://www.google.com/maps/dir/?api=1&destination=the+airport"
                              "&waypoints=petrol+pump%7Ca+pharmacy")


def test_maps_takes_nine_stops_at_most(box):
    run(box, "maps_route", destination="home", stops=";".join(f"s{i}" for i in range(9)))
    assert run(box, "add_stop", place="one more") == "Maps allows only nine stops."


def test_every_action_is_logged_with_its_result(box):
    run(box, "remember", text="buy milk")
    run(box, "open", name="youtube")
    run(box, "recall_notes")  # reading is not an action
    entries = box.log.entries()
    assert [(e["action"], e["target"], e["result"]) for e in entries] == [
        ("remember", "note", "done"), ("open", "youtube", "unconfirmed")]
    assert entries[0]["content"] == "buy milk" and entries[0]["device"] == "laptop"


def test_a_capability_marked_confirm_cannot_run_without_asking():
    done = []
    risky = Capability("send", "", lambda: Action("x", lambda: done.append(1), "Sent.", "Tried."),
                       risk="confirm")
    assert Toolbox([risky]).run(ToolCall("send", {})) == "Sorry, that didn't work." and done == []


def test_a_check_that_fails_is_said_as_a_failure():
    broken = Capability("x", "", lambda: Action("y", lambda: None, "Done.", "Tried.",
                                                verify=lambda: Status.FAILED))
    said = Toolbox([broken]).run(ToolCall("x", {}))
    assert said == "Sorry, that didn't work." and not said.ok


def test_a_forgotten_note_is_kept_aside_not_erased(box):
    run(box, "remember", text="buy milk")
    run(box, "forget_note", about="milk").do()
    assert box.store.notes() == [] and box.store.forgotten() == ["buy milk"]


def test_app_names_are_said_with_capitals(tmp_path):
    ctx, *_ = context(tmp_path, apps={"vs code": {"open": "vscode:"}})
    assert load(ctx).run(ToolCall("open", {"name": "vs code"})) == "I asked Windows to open VS Code."
