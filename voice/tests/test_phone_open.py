"""Opening apps on the phone: the laptop asks, the phone does and says what happened."""

import pytest

from adam_voice.capabilities import Context, load
from adam_voice.link.brain import Brain
from adam_voice.store import Store
from adam_voice.tools import ToolCall

APPS = {"youtube": {"open": "x", "site": "YouTube", "url": "https://www.youtube.com"}}


def make(tmp_path, name, answer):
    sent, started = [], []
    context = Context(Store(tmp_path / "a.db"), apps=APPS, start=started.append, timeout=0.0)
    queue = [[ToolCall("open", {"name": name})]]
    brain = Brain(lambda m: queue.pop(0), context, load(context))

    def perform(action):
        sent.append(action)
        return answer

    say = lambda words: brain.say("p1", words, None, {"open_app"}, perform)[0]
    return say, sent, started


def test_open_on_the_phone_without_naming_it(tmp_path):
    say, sent, started = make(tmp_path, "youtube", {"status": "opened", "label": "YouTube"})
    assert say("open youtube") == "I opened YouTube on your phone."
    assert sent == [{"action": "open_app", "name": "youtube", "url": "https://www.youtube.com"}]
    assert started == []  # nothing happened on the laptop


@pytest.mark.parametrize("answer,expected", [
    ({"status": "website"}, "Youtube isn't installed on your phone, so I opened its website."),
    ({"status": "missing"}, "Youtube isn't installed on your phone."),
    ({"status": "ambiguous", "options": ["YouTube", "YouTube Music"]},
     "Which one: YouTube or YouTube Music?"),
    ({"status": "background"}, "Android won't let me open that from the background. Open "
                               "Adam and allow it to appear on top."),
    ({"status": "launched"}, "Opening Youtube, though I can't see your screen to check."),
    ({"status": "failed", "label": "YouTube"}, "I couldn't open YouTube on your phone."),
    (None, "I asked your phone to open Youtube, but it didn't say whether it did."),
])
def test_the_phones_answer_is_what_is_said(tmp_path, answer, expected):
    say, _, _ = make(tmp_path, "youtube", answer)
    assert say("open youtube").casefold() == expected.casefold()


def test_an_app_the_laptop_has_never_heard_of_is_still_asked_for(tmp_path):
    say, sent, _ = make(tmp_path, "whatsapp", {"status": "opened", "label": "WhatsApp"})
    assert say("open whatsapp") == "I opened WhatsApp on your phone."
    assert sent[0]["url"] is None


def test_the_model_cannot_open_an_app_the_user_did_not_name(tmp_path):
    say, sent, _ = make(tmp_path, "instagram", {"status": "opened"})
    assert "Which app" in say("open something fun") and sent == []
