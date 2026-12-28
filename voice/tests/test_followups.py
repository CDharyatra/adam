"""Repeating, changing and undoing what was just asked, without saying it all again."""

from datetime import datetime

import pytest

from adam_voice.capabilities import Context, load
from adam_voice.link.brain import Brain
from adam_voice.state import State
from adam_voice.store import Store

NOW = datetime(2026, 12, 28, 15, 0)
ACTIONS = {"open_app", "open_link", "media", "find_contact", "whatsapp", "play_search", "clock"}


class Talk:
    def __init__(self, tmp_path):
        self.orders, self.laptop = [], []
        context = Context(Store(tmp_path / "a.db"), state=State(None), now=lambda: NOW,
                          start=self.laptop.append, run=self.laptop.append, timeout=0.0,
                          apps={"notepad": {"open": "notepad.exe"}})

        def llm(messages):
            raise AssertionError(f"the model was asked about {messages[-1]['content']!r}")
            yield

        self.context = context
        self.brain = Brain(llm, context, load(context))

    def say(self, words, actions=ACTIONS):
        def perform(order):
            self.orders.append(order)
            if order["action"] == "find_contact":
                if order["name"].lower() == "rahul":
                    return {"status": "ambiguous", "options": ["Rahul Das", "Rahul Sen"]}
                return {"status": "found", "label": order["name"].title()}
            return {"status": "done" if order["action"] != "clock" else "sent",
                    "label": order.get("name")}
        return self.brain.say("p1", words, None, actions, perform)[0]

    def timers(self):
        return [(label, due.strftime("%H:%M")) for _, label, due, _ in self.context.store.timers()]


@pytest.mark.parametrize("words", ["do that again", "again", "once more", "Play it again."])
def test_again(tmp_path, words):
    talk = Talk(tmp_path)
    talk.say("play Blinding Lights on Spotify")
    talk.say(words)
    assert [o["text"] for o in talk.orders] == ["Blinding Lights"] * 2


def test_on_my_laptop_instead(tmp_path):
    talk = Talk(tmp_path)
    talk.say("open notepad")
    talk.say("open it on my laptop instead")
    assert talk.laptop == ["notepad.exe"]


def test_i_meant_spotify(tmp_path):
    talk = Talk(tmp_path)
    talk.say("search YouTube for Blinding Lights")
    assert "Spotify" in talk.say("no, I meant Spotify")
    assert "open.spotify.com/search/Blinding%20Lights" in talk.orders[-1]["url"]


def test_the_same_for_someone_else(tmp_path):
    talk = Talk(tmp_path)
    talk.say("tell Priya that I'm on my way")
    talk.say("same thing for Asha")
    assert [(o["name"], o["text"]) for o in talk.orders if o["action"] == "whatsapp"] == [
        ("Priya", "I'm on my way"), ("Asha", "I'm on my way")]


def test_the_other_one(tmp_path):
    talk = Talk(tmp_path)
    talk.say("message Rahul that I'm here")
    talk.say("the first one")
    talk.say("no, the other Rahul")
    assert [o["name"] for o in talk.orders if o["action"] == "whatsapp"] == [
        "Rahul Das", "Rahul Sen"]


def test_i_said_fifteen_not_fifty(tmp_path):
    talk = Talk(tmp_path)
    talk.say("tell Priya that I'll be fifty minutes late")
    talk.say("I said fifteen, not fifty")
    assert talk.orders[-1]["text"] == "I'll be fifteen minutes late"


@pytest.mark.parametrize("first,undone", [
    ("pause", "play"), ("volume up", "volume_down"), ("next song", "previous")])
def test_undo_media(tmp_path, first, undone):
    talk = Talk(tmp_path)
    talk.say(f"{first} on my phone")
    talk.say("undo that")
    assert talk.orders[-1]["command"] == undone


@pytest.mark.parametrize("when,due", [
    ("6:30", "18:30"), ("at seven", "19:00"), ("9 am", "09:00"), ("in ten minutes", "15:10"),
    ("half an hour", "15:30"), ("four thirty pm", "16:30")])
def test_an_alarm_asks_for_the_time_and_takes_the_answer(tmp_path, when, due):
    talk = Talk(tmp_path)
    assert talk.say("set an alarm", actions=set()) == "For how long, or at what time?"
    assert "laptop" in talk.say(when, actions=set())
    assert [t for _, t in talk.timers()] == [due]


def test_make_it_seven_instead_replaces_the_alarm(tmp_path):
    talk = Talk(tmp_path)
    talk.say("set an alarm", actions=set())
    talk.say("6:30", actions=set())
    talk.say("make it 7 instead", actions=set())
    assert [t for _, t in talk.timers()] == ["19:00"]


def test_an_old_phone_alarm_is_said_to_be_still_there(tmp_path):
    talk = Talk(tmp_path)
    talk.say("set an alarm")
    talk.say("6:30")
    assert "old one is still set" in talk.say("make it 7 instead")


def test_an_hour_later(tmp_path):
    talk = Talk(tmp_path)
    talk.say("set an alarm", actions=set())
    talk.say("6 pm", actions=set())
    talk.say("make it an hour later", actions=set())
    assert [t for _, t in talk.timers()] == ["19:00"]


@pytest.mark.parametrize("words", ["do that again", "undo that", "make it 7 instead",
                                   "same thing for Asha"])
def test_with_nothing_before_it_says_so(tmp_path, words):
    talk = Talk(tmp_path)
    assert talk.say(words).startswith(("There's nothing", "I can't"))
    assert talk.orders == []


def test_a_phone_timer_can_be_changed(tmp_path):
    talk = Talk(tmp_path)
    talk.say("set a timer")
    talk.say("5 minutes")
    reply = talk.say("make it 10 minutes")
    assert "10 minute timer" in reply and talk.orders[-1]["seconds"] == 600


@pytest.mark.parametrize("words,due", [("an hour later", "19:00"), ("half an hour earlier", "17:30")])
def test_later_and_earlier_need_no_make_it(tmp_path, words, due):
    talk = Talk(tmp_path)
    talk.say("set an alarm", actions=set())
    talk.say("6 pm", actions=set())
    talk.say(words, actions=set())
    assert [t for _, t in talk.timers()] == [due]
