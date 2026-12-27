"""A command is carried out, not remembered: earlier replies are never a substitute."""

import pytest

from adam_voice.capabilities import Context, load
from adam_voice.link.brain import Brain
from adam_voice.store import Store
from adam_voice.tools import ToolCall

APPS = {"youtube": {"open": "https://youtube.com"}, "notepad": {"open": "notepad.exe"},
        "vs code": {"open": "vscode:"}}


def make(tmp_path, llm=None):
    started, seen, turns = [], [], []
    context = Context(Store(tmp_path / "a.db"), apps=APPS, start=started.append, timeout=0.0)

    def model(messages):
        seen.append(messages)
        yield from llm(messages) if llm else iter(["It is already open."])

    brain = Brain(model, context, load(context), record=turns.append)
    perform = lambda order: {"status": "opened", "label": order["name"]}
    say = lambda text: brain.say("p1", text, None, {"open_app"}, perform)[0]
    return say, started, seen, turns


@pytest.mark.parametrize("words", ["open youtube on my laptop", "Open YouTube on my laptop, please",
                                   "can you open youtube on my laptop", "launch youtube on the laptop",
                                   "hey adam open you tube on my laptop."])
def test_a_plain_open_runs_every_time_without_the_model(tmp_path, words):
    say, started, seen, _ = make(tmp_path)
    for _ in range(3):
        say(words)
    assert started == ["https://youtube.com"] * 3 and seen == []


def test_open_on_the_phone_and_open_it_again(tmp_path):
    say, _, seen, _ = make(tmp_path)
    assert say("open whatsapp") == "I opened whatsapp on your phone."
    assert say("open it again") == "I opened whatsapp on your phone." and seen == []


@pytest.mark.parametrize("words", ["open youtube and play some jazz", "open my chat with rahul",
                                   "open notepad and calculator", "open my adam project",
                                   "how do I open a jar"])
def test_anything_more_is_left_to_the_model(tmp_path, words):
    say, _, seen, _ = make(tmp_path)
    say(words)
    assert seen


def test_a_command_answered_without_acting_is_asked_again_without_the_old_talk(tmp_path):
    def llm(messages):
        if messages[-1]["content"] == "remember milk" or len(messages) == 2:
            yield ToolCall("remember", {"text": "milk"})
        else:
            yield "Already done."

    say, _, seen, turns = make(tmp_path, llm)
    say("remember milk")
    assert say("save that once more") == "I'll remember that."
    assert len(seen[-1]) == 2 and [c["tool"] for c in turns[-1]["calls"]] == ["remember"]


def test_what_it_cannot_do_inside_an_app_is_admitted(tmp_path):
    say, _, _, _ = make(tmp_path, lambda m: iter([ToolCall("open", {"name": "youtube"})]))
    reply = say("in youtube play bugpuffer on my laptop")
    assert "I can't search or play things inside apps yet." in reply


def test_each_turn_records_how_long_it_took(tmp_path):
    say, _, _, turns = make(tmp_path)
    say("open notepad on my laptop")
    assert turns[0]["seconds"] >= 0
