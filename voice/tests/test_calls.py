"""Calling a contact: looked up on the phone, and only dialled after a yes."""

import pytest

from adam_voice.capabilities import Context, load
from adam_voice.link.brain import Brain
from adam_voice.store import Store


def make(tmp_path, found={"status": "found", "label": "Mum"}):
    orders = []
    context = Context(Store(tmp_path / "a.db"))

    def model(messages):
        raise AssertionError("the model was asked")

    brain = Brain(model, context, load(context))

    def perform(order):
        orders.append((order["action"], order["name"]))
        return found if order["action"] == "find_contact" else {"status": "calling"}

    return lambda words: brain.say("p1", words, None, {"call"}, perform), orders


@pytest.mark.parametrize("words", ["call mum", "Call Mum.", "can you please ring mum",
                                   "phone mum on my phone"])
def test_it_asks_first(tmp_path, words):
    say, orders = make(tmp_path)
    assert say(words) == ("Call Mum?", True)
    assert [(a, n.lower()) for a, n in orders] == [("find_contact", "mum")]


@pytest.mark.parametrize("answer", ["yes", "yes, call her", "yeah go ahead"])
def test_yes_dials(tmp_path, answer):
    say, orders = make(tmp_path)
    say("call mum")
    assert say(answer)[0] == "Calling Mum."
    assert orders[-1] == ("call", "Mum")


def test_no_does_not(tmp_path):
    say, orders = make(tmp_path)
    say("call mum")
    assert say("no")[0] == "Okay, I left it."
    assert [a for a, _ in orders] == ["find_contact"]


@pytest.mark.parametrize("found,reply", [
    ({"status": "missing"}, "I can't find mum in your contacts."),
    ({"status": "ambiguous", "options": ["Rahul S", "Rahul K"]}, "Which one: Rahul S or Rahul K?"),
    ({"status": "denied"}, "Allow Adam to see your contacts and make calls, then ask again."),
])
def test_what_the_phone_found_is_what_is_said(tmp_path, found, reply):
    say, _ = make(tmp_path, found)
    assert say("call mum") == (reply, False)


def test_the_laptop_cannot_call(tmp_path):
    say, orders = make(tmp_path)
    assert say("call mum on my laptop")[0] == "I can't make calls from your laptop."
    assert orders == []
