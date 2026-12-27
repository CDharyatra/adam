"""Plain sums are worked out, not guessed by the model."""

import pytest

from adam_voice.capabilities import Context, load
from adam_voice.store import Store


def answer(tmp_path, words):
    box = load(Context(Store(tmp_path / "a.db")))
    calls = [c for c in box.intercept(words) if c.name == "calculate"]
    return box.run(calls[0]) if calls else None


@pytest.mark.parametrize("words,said", [
    ("what is seven times six", "42."), ("What is 7 x 6?", "42."), ("what's 7*6", "42."),
    ("what is fifteen plus twenty seven", "42."), ("what is a hundred divided by four", "25."),
    ("calculate 10 minus 12", "-2."), ("what is 2 divided by 3", "0.6667."),
    ("what is one thousand two hundred and five plus five", "1210."),
    ("what is 5 divided by 0", "You can't divide by zero."),
])
def test_a_plain_sum(tmp_path, words, said):
    assert answer(tmp_path, words) == said


@pytest.mark.parametrize("words", ["what is the time", "what is seven eleven", "how many times did it ring",
                                   "set a timer for five minutes", "what is 2 plus 3 times 4",
                                   "what is nine to five"])
def test_anything_else_is_left_to_the_model(tmp_path, words):
    assert answer(tmp_path, words) is None


def test_the_model_is_not_given_this_as_a_tool(tmp_path):
    names = [s["function"]["name"] for s in load(Context(Store(tmp_path / "a.db"))).specs()]
    assert "calculate" not in names


@pytest.mark.parametrize("words", ["What seven times six", "seven times six", "whats 7 times 6?",
                                   "Adam, what's seven times six"])
def test_the_ways_a_recogniser_writes_it(tmp_path, words):
    from adam_voice.capabilities import Context, load
    from adam_voice.store import Store
    box = load(Context(Store(tmp_path / "a.db")))
    assert [box.run(call) for call in box.intercept(words) if call.name == "calculate"] == ["42."]
