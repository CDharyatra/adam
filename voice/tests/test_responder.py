import threading
from datetime import datetime

import numpy as np

from adam_voice.responder import Responder
from adam_voice.speaker import Player


class InstantPlayer(Player):
    """Plays each chunk the moment it is queued."""

    def play(self, samples, text):
        super().play(samples, text)
        self.fill(np.zeros(len(samples), np.float32))


def synthesize(text):
    return np.ones(10, np.float32), 24000


def answer(*deltas):
    def stream(messages):
        answer.messages = messages
        yield from deltas
    return stream


def test_reply_is_spoken_in_chunks_and_remembered():
    player = InstantPlayer()
    r = Responder(answer("Sure, ", "it is Tokyo."), synthesize, player)
    r.respond("capital of Japan?")
    r.wait()
    assert player.started == ["Sure,", "it is Tokyo."] and not r.busy
    assert r.history == [{"role": "user", "content": "capital of Japan?"},
                         {"role": "assistant", "content": "Sure, it is Tokyo."}]
    r.respond("and tomorrow?")
    r.wait()
    assert [m["role"] for m in answer.messages] == ["system", "user", "assistant", "user"]


def test_llm_failure_is_spoken_and_not_remembered():
    def broken(messages):
        raise OSError("server gone")
        yield

    player = InstantPlayer()
    r = Responder(broken, synthesize, player)
    r.respond("hi")
    r.wait()
    assert "not responding" in player.started[0] and r.history == []


def test_cancel_stops_further_audio():
    release = threading.Event()

    def slow(messages):
        yield "One. "
        release.wait(5)
        yield "Two. "

    player = InstantPlayer()
    spoken = threading.Event()
    r = Responder(slow, synthesize, player, on_chunk=lambda text: spoken.set())
    r.respond("count")
    assert spoken.wait(5)
    r.cancel()
    release.set()
    r.wait()
    assert player.started == ["One."]
    assert r.history[-1] == {"role": "assistant", "content": "One."}


def test_question_cut_off_before_any_audio_is_joined_with_what_follows():
    import threading
    release, asked = threading.Event(), []

    def stream(messages):
        asked.append(messages[-1]["content"])
        if len(asked) == 1:
            release.wait(2)
        yield "Fine."

    responder = Responder(stream, synthesize, InstantPlayer())
    responder.respond("remind me to")
    while not asked:
        pass
    responder.cancel()
    release.set()
    responder.respond("call the bank")
    responder.wait()
    assert asked[-1] == "remind me to call the bank"
    assert responder.history[0]["content"] == "remind me to call the bank"


def test_the_model_is_told_the_time_is_local_and_which_zone():
    r = Responder(answer("Sure."), synthesize, InstantPlayer())
    r.respond("what time is it in India?")
    r.wait()
    system = answer.messages[0]["content"]
    zone = datetime.now().astimezone().tzname()
    assert f"local time on this laptop ({zone}, UTC" in system
