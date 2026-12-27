"""The commands that failed on the phone on 27 December, and the general faults behind them."""

import json

import pytest

from adam_voice.actionlog import ConversationLog
from adam_voice.capabilities import Context, load
from adam_voice.link.brain import Brain
from adam_voice.screen import Window, shows
from adam_voice.store import Store
from adam_voice.tools import ToolCall

APPS = {
    "notepad": {"open": "notepad.exe", "process": "Notepad.exe"},
    "youtube": {"open": "https://www.youtube.com", "site": "YouTube",
                "url": "https://www.youtube.com"},
    "whatsapp": {"open": "https://web.whatsapp.com", "site": "WhatsApp",
                 "url": "https://web.whatsapp.com"},
    "gmail": {"open": "https://mail.google.com", "site": "Gmail", "url": "https://mail.google.com"},
}


class Rig:
    def __init__(self, tmp_path, model=(), phone=None, installed=()):
        self.started, self.ran, self.orders, self.missed, self.windows = [], [], [], [], []
        self.queue = [list(calls) for calls in model]
        self.context = Context(
            Store(tmp_path / "a.db"), apps=APPS, timeout=0.0, start=self._start, run=self._run,
            windows=lambda: self.windows, tabs=lambda h: [], focus=lambda h: True,
            processes=lambda: [], installed=lambda: list(installed), unsupported=self.missed.append)
        self.phone = phone or {"status": "opened"}
        self.brain = Brain(self._model, self.context, load(self.context))

    def _model(self, messages):
        assert self.queue, f"the model was asked: {messages[-1]['content']!r}"
        return self.queue.pop(0)

    def _start(self, what):
        self.started.append(what)
        if "search_query=" in what:
            query = what.split("search_query=")[1].replace("+", " ")
            self.windows = [Window(1, f"{query} - YouTube - Microsoft Edge", "msedge.exe")]

    def _run(self, args):
        self.ran.append(args)
        name = args[-1].replace("\\", "/").rsplit("/", 1)[-1]
        self.windows = [Window(2, f"{name} - Notepad", "Notepad.exe")]

    def say(self, words):
        def perform(order):
            self.orders.append(order)
            return self.phone
        return self.brain.say("p1", words, None, {"open_app", "open_link", "media"}, perform)[0]

    def typed(self):
        with open(self.ran[-1][-1], encoding="utf-8") as note:
            return note.read()


@pytest.mark.parametrize("words", [
    "open notepad and type i love you on my laptop", "now type i love you on laptop",
    "type i love you in notepad on the pc", "open notepad on laptop and write i love you",
])
def test_typing_into_notepad_on_the_laptop(tmp_path, words):
    rig = Rig(tmp_path)
    assert rig.say(words) == 'I typed "i love you" into Notepad.'
    assert rig.ran[-1][0] == "notepad.exe" and rig.typed() == "i love you"


def test_typing_is_not_dropped_on_the_phone(tmp_path):
    rig = Rig(tmp_path)
    reply = rig.say("open notepad and type that I love you")
    assert reply == ("I can't type into apps on your phone. Say it again with \"on my laptop\" "
                     "and I'll type it into Notepad there.")
    assert rig.ran == [] and rig.orders == []


@pytest.mark.parametrize("words", [
    "now in YouTube search bigpuffer", "open YouTube and search for bigpuffer",
    "search youtube for bigpuffer", "search for bigpuffer on youtube",
])
def test_youtube_search_on_the_phone(tmp_path, words):
    rig = Rig(tmp_path)
    assert rig.say(words) == "Here are the YouTube results for bigpuffer on your phone."
    assert rig.orders == [{"action": "open_link", "name": "youtube",
                           "url": "https://www.youtube.com/results?search_query=bigpuffer"}]


def test_a_follow_up_search_stays_where_youtube_was_just_opened(tmp_path):
    rig = Rig(tmp_path)
    rig.say("open YouTube on laptop")
    assert rig.say("now in YouTube search bigpuffer") == (
        "Here are the YouTube results for bigpuffer on your laptop.")
    assert rig.started[-1].endswith("search_query=bigpuffer") and rig.orders == []


def test_search_on_a_named_laptop(tmp_path):
    rig = Rig(tmp_path)
    assert rig.say("search youtube for lo-fi beats on laptop") == (
        "Here are the YouTube results for lo-fi beats on your laptop.")


@pytest.mark.parametrize("words", ["open WhatsApp web in laptop", "open whatsapp web on laptop",
                                   "open notepad in laptop"])
def test_in_laptop_without_my_is_understood_without_the_model(tmp_path, words):
    rig = Rig(tmp_path)
    reply = rig.say(words)
    assert rig.orders == [] and len(rig.started) == 1 and "can only open" not in reply


def test_any_installed_app_can_be_opened_on_the_laptop(tmp_path):
    rig = Rig(tmp_path, installed=[("Microsoft Word", "word!App"), ("WordPad", "pad!App")])
    rig.say("open word on my laptop")
    assert rig.started == ["shell:AppsFolder\\word!App"]
    assert rig.say("open tiktok on my laptop") == "tiktok isn't installed on your laptop."


def test_the_model_can_say_it_cannot_and_it_is_noted(tmp_path):
    words = "send a message on WhatsApp to deepika saying hi"
    rig = Rig(tmp_path, model=[[ToolCall("unsupported", {"request": "send WhatsApp messages"})]])
    assert rig.say(words) == "I can't send WhatsApp messages yet."
    assert rig.missed == [words]


def test_an_unrelated_app_picked_by_the_model_is_not_asked_about(tmp_path):
    words = "send a message on WhatsApp to deepika saying hi"
    rig = Rig(tmp_path, model=[[ToolCall("open", {"name": "gmail"})]])
    assert rig.say(words) == "I can't do that yet."
    assert rig.orders == [] and rig.missed == [words]


def test_the_log_hides_passwords_and_codes(tmp_path):
    log = ConversationLog(tmp_path / "c.jsonl", version="abc123")
    log.add({"said": "my OTP is 445566", "reply": "445566, got it",
             "calls": [{"tool": "remember", "arguments": {"text": "445566"}, "result": "ok"}]})
    log.add({"said": "open youtube", "reply": "Done."})
    first, second = [json.loads(l) for l in (tmp_path / "c.jsonl").read_text().splitlines()]
    assert "445566" not in json.dumps(first) and second["said"] == "open youtube"
    assert second["version"] == "abc123"


def test_the_log_records_what_the_phone_answered(tmp_path):
    turns = []
    rig = Rig(tmp_path, phone={"status": "missing"})
    rig.brain.record = turns.append
    rig.say("open tiktok")
    assert turns[0]["phone"] == [{"order": "open_app", "status": "missing"}]


@pytest.mark.parametrize("tab,site", [
    ("(178) WhatsApp - High memory usage - 995 MB", "WhatsApp"),
    ("(3) YouTube", "YouTube"), ("(99+) WhatsApp", "WhatsApp"),
    ("YouTube - High memory usage - 1.2 GB - Audio playing", "YouTube"),
])
def test_tabs_with_unread_counts_and_memory_notes_are_recognised(tab, site):
    assert shows(tab, site)


def test_a_bare_app_name_opens_it(tmp_path):
    rig = Rig(tmp_path)
    assert rig.say("whatsapp") == "I opened WhatsApp on your phone."


@pytest.mark.parametrize("words,left", [
    ("open youtube and like the first video", "like the first video"),
    ("open youtube then subscribe to the channel", "subscribe to the channel"),
])
def test_a_part_the_model_leaves_out_is_said(tmp_path, words, left):
    rig = Rig(tmp_path, model=[[ToolCall("open", {"name": "youtube"})]])
    assert rig.say(words) == f"I opened YouTube on your phone. I didn't do this part: {left}."


def test_nothing_is_reported_left_out_when_every_part_had_a_call(tmp_path):
    calls = [ToolCall("open", {"name": "youtube"}),
             ToolCall("unsupported", {"request": "like videos"})]
    rig = Rig(tmp_path, model=[calls])
    assert "didn't do" not in rig.say("open youtube and like the first video")


def test_a_search_nobody_asked_for_is_not_run(tmp_path):
    calls = [ToolCall("search_youtube", {"query": "MKBHD subscribe"})]
    rig = Rig(tmp_path, model=[calls])
    assert rig.say("subscribe to MKBHD") == "I can't do that yet."
    assert rig.orders == [] and rig.missed == ["subscribe to MKBHD"]


def test_the_same_phrase_is_synthesized_once():
    from adam_voice.stages.tts import Remembered
    made = []
    speak = Remembered(lambda text: made.append(text) or (text, 1))
    assert speak("Done.") == speak("Done.") == ("Done.", 1) and made == ["Done."]


@pytest.mark.parametrize("call", [
    ToolCall("type_in_notepad", {"text": "Priyanka Chopra"}),
    ToolCall("unsupported", {"request": "answer that"}),
    ToolCall("search_youtube", {"query": "Priyanka Chopra"}),
])
def test_a_question_is_answered_in_words_not_with_a_stray_action(tmp_path, call):
    rig = Rig(tmp_path, model=[[call]])
    rig.brain.words = lambda messages: iter(["An actor."])
    assert rig.say("who is Priyanka Chopra") == "An actor."
    assert rig.ran == [] and rig.orders == [] and rig.missed == []
