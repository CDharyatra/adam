"""Play, pause, skip and seek, on whichever device is meant, checked afterwards."""

from dataclasses import replace

import pytest

from adam_voice.capabilities import Context, load
from adam_voice.link.brain import Brain
from adam_voice.media import Playing
from adam_voice.store import Store


class Player:
    """A laptop media session that does what it is told, unless stubborn."""

    def __init__(self, playing=None, stubborn=False):
        self.playing, self.stubborn, self.sent = playing, stubborn, []

    def now(self):
        return self.playing

    def send(self, command, seconds=0):
        self.sent.append((command, seconds))
        if self.playing and not self.stubborn:
            change = {"play": {"playing": True}, "pause": {"playing": False},
                      "next": {"title": "Second song", "position": 0.0},
                      "previous": {"title": "Zeroth song", "position": 0.0},
                      "seek": {"position": max(self.playing.position + seconds, 0.0)}}[command]
            self.playing = replace(self.playing, **change)
        return True


SONG = Playing("Edge", "First song", "Someone", True, 100.0)


def make(tmp_path, player, phone=None):
    orders = []
    context = Context(Store(tmp_path / "a.db"), media=player, timeout=0.0)

    def model(messages):
        raise AssertionError("the model was asked")

    def perform(order):
        orders.append((order["command"], order["seconds"]))
        return {"status": phone(order["command"])} if phone else None

    brain = Brain(model, context, load(context))
    return lambda text: brain.say("p1", text, None, {"open_app", "media"}, perform)[0], orders


@pytest.mark.parametrize("words,command", [
    ("pause", "pause"), ("Pause the video please", "pause"), ("can you pause the music", "pause"),
    ("stop playing", "pause"), ("resume", "play"), ("unpause it", "play"), ("play", "play"),
    ("next", "next"), ("skip this song", "next"), ("play the next one", "next"),
    ("previous", "previous"), ("go to the previous track", "previous"),
])
def test_said_many_ways_on_the_laptop(tmp_path, words, command):
    player = Player(replace(SONG, playing=command != "play"))
    say, orders = make(tmp_path, player)
    say(f"{words} on my laptop")
    assert player.sent == [(command, 0)] and orders == []


@pytest.mark.parametrize("words,seconds", [
    ("go back 30 seconds", -30), ("rewind thirty seconds", -30), ("skip ahead 10 seconds", 10),
    ("go forward one minute", 60), ("jump back 15 seconds in the video", -15),
    ("move forward a minute", 60),
])
def test_seeking(tmp_path, words, seconds):
    player = Player(SONG)
    say, _ = make(tmp_path, player)
    reply = say(f"{words} on my laptop")
    assert player.sent == [("seek", seconds)] and reply.startswith("Went ")


def test_success_is_only_claimed_when_the_player_shows_it(tmp_path):
    say, _ = make(tmp_path, Player(SONG, stubborn=True))
    assert say("pause on my laptop") == "I asked your laptop to pause, but it still looks like it's playing."
    assert "can't see that it changed" in say("next on my laptop")
    assert "didn't move" in say("go back 30 seconds on my laptop")


def test_what_is_playing(tmp_path):
    say, _ = make(tmp_path, Player(SONG))
    assert say("what's playing on my laptop?") == "First song by Someone is playing on your laptop."
    say, _ = make(tmp_path, Player(None))
    assert say("what song is this on my laptop") == "Nothing is playing on your laptop."


def test_the_phone_is_preferred_when_spoken_to(tmp_path):
    player = Player(SONG)
    say, orders = make(tmp_path, player, lambda command: "done")
    assert say("pause") == "Paused on your phone."
    assert orders == [("pause", 0)] and player.sent == []


def test_nothing_on_the_phone_means_the_laptop_is_meant(tmp_path):
    player = Player(SONG)
    say, _ = make(tmp_path, player, lambda command: "nothing")
    assert say("pause") == "Paused on your laptop: First song."


def test_a_named_phone_is_not_swapped_for_the_laptop(tmp_path):
    player = Player(SONG)
    say, _ = make(tmp_path, player, lambda command: "nothing")
    assert say("pause my phone") == "Nothing is playing on your phone."
    assert player.sent == []


def test_what_the_phone_cannot_do_is_handed_over(tmp_path):
    say, _ = make(tmp_path, Player(None), lambda command: "unsupported")
    assert say("go back 30 seconds") == (
        "I can't seek on your phone. Double-tap the left side of the video to go back.")
    say, _ = make(tmp_path, Player(None), lambda command: "playing_unknown")
    assert "can't see what" in say("what's playing?")


@pytest.mark.parametrize("words,command", [
    ("volume up", "volume_up"), ("turn it down", "volume_down"), ("louder", "volume_up"),
    ("mute", "mute"),
])
def test_volume_on_the_phone(tmp_path, words, command):
    say, orders = make(tmp_path, Player(None), lambda c: "done")
    say(words)
    assert orders == [(command, 0)]


@pytest.mark.parametrize("words", ["play blinding lights", "next week remind me to call",
                                   "pause and then open notepad", "what's playing at the cinema"])
def test_other_sentences_go_to_the_model(tmp_path, words):
    context = Context(Store(tmp_path / "a.db"), media=Player(SONG))
    assert [c for c in load(context).intercept(words) if c.name == "media"] == []


class Speaker:
    def __init__(self, muted):
        self.state = muted

    def muted(self):
        return self.state

    def set(self, muted):
        self.state = muted


@pytest.mark.parametrize("words,start,end,reply", [
    ("mute", False, True, "Muted your laptop."),
    ("mute it", True, True, "Your laptop is already muted."),
    ("unmute", True, False, "Unmuted your laptop."),
    ("unmute the sound", False, False, "Your laptop isn't muted."),
])
def test_mute_and_unmute_are_not_a_toggle(tmp_path, words, start, end, reply):
    speaker = Speaker(start)
    context = Context(Store(tmp_path / "a.db"), media=Player(None), speaker=speaker, timeout=0.0)
    brain = Brain(lambda m: "", context, load(context))
    said, _ = brain.say("p1", f"{words} on my laptop", None, set(), None)
    assert (said, speaker.state) == (reply, end)


def test_the_phone_is_told_which_of_the_two(tmp_path):
    say, orders = make(tmp_path, Player(None), lambda c: "done")
    assert say("unmute") == "Unmuted your phone." and say("mute") == "Muted your phone."
    assert orders == [("unmute", 0), ("mute", 0)]
    say, _ = make(tmp_path, Player(None), lambda c: "already")
    assert say("unmute") == "Your phone isn't muted."
