"""Nothing is created or changed from a sentence that is not clearly a request."""

import pytest

from adam_voice.capabilities import Context, load
from adam_voice.responder import CLAIM
from adam_voice.store import Store
from adam_voice.tools import Confirm, ToolCall

TIMER = ToolCall("set_timer", {"label": "meeting", "minutes": 10})


def box(tmp_path):
    context = Context(Store(tmp_path / "a.db"))
    return context, load(context)


@pytest.mark.parametrize("said", [
    "I'll be 10 minutes late.", "I will be there in ten minutes", "I'm running 10 minutes late",
    "The meeting starts in 10 minutes", "He said the timer goes off in 10 minutes",
    "I set an alarm 10 minutes ago", "Don't set a timer for 10 minutes",
])
def test_a_statement_only_gets_a_question(tmp_path, said):
    context, tools = box(tmp_path)
    result = tools.run(TIMER, said)
    assert isinstance(result, Confirm) and result.question.endswith("?")
    assert context.store.timers() == []


@pytest.mark.parametrize("said", [
    "Set a timer for 10 minutes", "Remind me about the meeting in 10 minutes",
    "Can you set a reminder for the meeting in 10 minutes", "10 minute timer",
    "I need a reminder in 10 minutes", "Don't let me forget the meeting, remind me in 10 minutes",
    "I'll be busy, so wake me in 10 minutes",
])
def test_a_request_is_done(tmp_path, said):
    context, tools = box(tmp_path)
    assert not isinstance(tools.run(TIMER, said), Confirm)
    assert len(context.store.timers()) == 1


def test_yes_does_it(tmp_path):
    context, tools = box(tmp_path)
    tools.run(TIMER, "I'll be 10 minutes late").do()
    assert len(context.store.timers()) == 1


@pytest.mark.parametrize("call,said", [
    (ToolCall("remember", {"text": "I parked on level 3"}), "I parked on level 3"),
    (ToolCall("save_place", {"name": "home"}), "I am almost home"),
    (ToolCall("type_in_notepad", {"text": "hello"}), "He said hello"),
])
def test_other_changes_ask_too(tmp_path, call, said):
    context, tools = box(tmp_path)
    assert isinstance(tools.run(call, said), Confirm)
    assert context.store.notes() == []


@pytest.mark.parametrize("reply", [
    "I've noted that you parked on level 3.", "I'll remember that.", "I have set a reminder.",
    "Okay, I'll remind you.", "I've sent it to him.",
])
def test_a_claim_with_nothing_done_is_not_spoken(reply):
    assert CLAIM.search(reply)


@pytest.mark.parametrize("reply", [
    "Level 3, got it.", "I haven't saved anything.", "I can't send messages yet.",
    "I have no information about that.", "You could set a reminder.",
])
def test_ordinary_replies_are_not_claims(reply):
    assert not CLAIM.search(reply)


def test_the_words_timer_are_not_the_label(tmp_path):
    context, tools = box(tmp_path)
    call = ToolCall("set_timer", {"label": "set a timer", "minutes": 5})
    assert tools.run(call, "set a timer for 5 minutes") == "Timer set for 5 minutes."
