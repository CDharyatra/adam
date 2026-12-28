"""Sentences from a real phone session (2026-12-28) that went wrong."""

from adam_voice.capabilities import Context, load
from adam_voice.link.brain import Brain
from adam_voice.state import State
from adam_voice.store import Store
from adam_voice.tools import ToolCall

ACTIONS = {"open_app", "open_link", "media", "play_search", "find_contact", "call", "whatsapp"}


class Phone:
    def __init__(self, tmp_path, model=(), chat="Sure."):
        self.orders, self.laptop = [], []
        context = Context(Store(tmp_path / "a.db"), state=State(None), start=self.laptop.append,
                          run=self.laptop.append, timeout=0.0,
                          apps={"spotify": {"open": "spotify:"}, "notepad": {"open": "n.exe"}})
        replies = list(model)

        def llm(messages):
            assert replies, f"the model was asked about {messages[-1]['content']!r}"
            yield replies.pop(0)

        def words(messages):
            yield chat

        self.context = context
        self.brain = Brain(llm, context, load(context), words=words)

    def say(self, words):
        perform = lambda o: self.orders.append(o) or {"status": "done", "label": o.get("name")}
        return self.brain.say("p1", words, None, ACTIONS, perform)[0]


def test_play_a_named_song_on_spotify(tmp_path):
    phone = Phone(tmp_path)
    reply = phone.say("Okay, Adam, can you play it's the end of the world on Spotify")
    assert reply == "Playing it's the end of the world on Spotify."
    assert phone.orders == [{"action": "play_search", "name": "spotify",
                             "text": "it's the end of the world"}]


def test_search_in_spotify_searches_spotify(tmp_path):
    phone = Phone(tmp_path)
    phone.say("Can you search it's the end of the world in Spotify")
    assert phone.orders[0]["action"] == "open_link"
    assert phone.orders[0]["url"] == (
        "https://open.spotify.com/search/it%27s%20the%20end%20of%20the%20world")


def test_play_the_song_means_the_one_just_mentioned(tmp_path):
    phone = Phone(tmp_path)
    phone.say("search for Blinding Lights on Spotify")
    phone.say("Okay, so uh, can you play the song")
    assert phone.orders[-1] == {"action": "play_search", "name": "spotify",
                                "text": "Blinding Lights"}


def test_after_opening_spotify_search_means_spotify(tmp_path):
    phone = Phone(tmp_path, model=[])
    phone.say("Can you open Spotify")
    phone.say("search for lo-fi beats")
    assert phone.orders[-1]["name"] == "spotify"


def test_type_something_asks_what_and_stays_on_the_laptop(tmp_path):
    phone = Phone(tmp_path)
    phone.say("open notepad on my laptop")
    assert phone.say("Can you type something in the notepad") == "What should I type?"
    assert "Notepad" in phone.say("Carpe diem")
    assert phone.orders == [] and phone.context.state.task() is None


def test_a_statement_is_answered_not_refused(tmp_path):
    call = ToolCall("search_youtube", {"query": "thought of the day"})
    phone = Phone(tmp_path, model=[call], chat="Thanks, I'll use it.")
    assert phone.say("I have given you the permission to appear on top") == "Thanks, I'll use it."
    assert phone.orders == []


def test_a_statement_does_not_check_the_media(tmp_path):
    phone = Phone(tmp_path, model=[ToolCall("media", {"action": "playing"})], chat="All right.")
    assert phone.say("No nothing is being played on my phone") == "All right."
    assert phone.orders == []


def test_picking_from_results_is_said_to_be_missing(tmp_path):
    phone = Phone(tmp_path)
    assert phone.say("Can you play the first video") == (
        "I can't pick a video from the results yet. Tap the one you want.")
    assert phone.orders == []


def test_a_finished_task_is_not_asked_about_again(tmp_path):
    phone = Phone(tmp_path)
    phone.say("Can you type something in the notepad on my laptop")
    assert "what should I type" not in phone.say("type the thought of the day on my laptop")
