"""Whether something is open is looked up every time, never remembered."""

import pytest

from adam_voice.capabilities import Context, load
from adam_voice.link.brain import Brain
from adam_voice.screen import Window
from adam_voice.store import Store
from adam_voice.tools import ToolCall
from test_screen import Desk, edge

APPS = {"youtube": {"open": "https://youtube.com", "site": "YouTube"},
        "notepad": {"open": "notepad.exe", "process": "Notepad.exe"}}
NOTEPAD = Window(2, "Untitled - Notepad", "Notepad.exe")


def make(tmp_path, desk, *replies):
    queue, asked = list(replies), []
    context = Context(Store(tmp_path / "a.db"), apps=APPS, start=lambda target: None, timeout=0.0,
                      windows=desk.windows, tabs=desk.tabs, focus=desk.focus,
                      processes=desk.processes)

    def llm(messages):
        asked.append(messages[-1]["content"])
        yield from queue.pop(0)

    brain = Brain(llm, context, load(context))
    return lambda text, who="p1": brain.say(who, text, None, {"open_app"})[0], asked


def test_each_question_looks_again_without_asking_the_model(tmp_path):
    desk = Desk([edge()], {1: ["News", "YouTube"]}, running=["msedge.exe"])
    say, asked = make(tmp_path, desk)
    first = say("is youtube open on my laptop?")
    assert "Yes, YouTube is open in a tab in Edge." in first
    desk.tab_names[1] = ["News"]  # the tab is closed
    assert "every tab in Edge" in say("check again") and "No" in say("check again")
    desk.open = []  # the browser is closed but keeps running
    assert "has no window open, though it's still running" in say("I closed it, check again")
    desk.running = []
    assert "No browser is open" in say("is it still open?")
    assert asked == []  # the model never got to guess


def test_tabs_that_cannot_be_read_are_admitted(tmp_path):
    say, _ = make(tmp_path, Desk([edge(minimised=True)], running=["msedge.exe"]))
    assert "I can't tell" in say("is youtube open on my laptop")


def test_notepad_open_running_and_closed(tmp_path):
    desk = Desk([NOTEPAD])
    say, _ = make(tmp_path, desk)
    assert "Yes, Notepad is open." in say("is notepad open on my laptop")
    desk.open = []
    assert "No, Notepad isn't open." in say("I closed notepad, check again")


def test_the_phone_cannot_be_looked_into(tmp_path):
    say, _ = make(tmp_path, Desk())
    assert say("is youtube open?") == ("I can't tell whether YouTube is open on your phone. "
                                       "Android doesn't let me see that.")


def test_check_again_asks_about_the_device_last_talked_about(tmp_path):
    desk = Desk([NOTEPAD])
    say, _ = make(tmp_path, desk, [ToolCall("open", {"name": "notepad"})])
    say("open notepad on my laptop")
    assert "Yes, Notepad is open." in say("is it still open?")


@pytest.mark.parametrize("words", ["how do I open youtube", "is it possible to open youtube",
                                   "open notepad again", "what time does the shop open"])
def test_other_sentences_still_go_to_the_model(tmp_path, words):
    say, asked = make(tmp_path, Desk(), ["Fine."])
    say(words)
    assert asked == [words]
