"""The phone as the engine's microphone and speaker."""

import struct
import time

import numpy as np

from adam_voice.link.voice import MISSED, RemotePlayer, VoiceSession
from adam_voice.listen import Final, Partial
from adam_voice.responder import Responder


def test_chunks_are_sent_numbered_and_the_engine_waits_for_the_phone():
    sent, audio, clock = [], [], [0.0]
    player = RemotePlayer(lambda type, **f: sent.append((type, f)), audio.append, lambda: clock[0])
    player.play(np.ones(24000, np.float32), "Tokyo.")
    assert sent == [("speak", {"id": 1, "text": "Tokyo."})]
    assert struct.unpack("<I", audio[0][:4]) == (1,) and len(audio[0]) == 4 + 48000
    assert not player.idle and player.started == []
    player.reported(1, "started")
    assert player.started == ["Tokyo."]
    player.reported(1, "done")
    assert player.idle
    player.play(np.ones(24000, np.float32), "Again.")
    clock[0] += 10  # the phone went quiet about it
    assert player.idle


def test_a_dropped_chunk_reported_late_is_ignored():
    sent = []
    player = RemotePlayer(lambda type, **f: sent.append(type), lambda data: None)
    player.play(np.ones(100, np.float32), "one")
    player.flush()
    player.reported(1, "started")
    assert player.idle and player.started == [] and sent[-1] == "flush"


class Listener:
    """Scripted by block number: {n: (active after it, event)}."""
    def __init__(self, script):
        self.script, self.active, self.barging, self.n = script, False, False, 0
        self.last_speech, self.speech = 0.0, 0.0

    def feed(self, frame):
        self.n += 1
        self.active, event = self.script.get(self.n, (self.active, None))
        self.speech = 0.9 if self.active else 0.0
        if isinstance(event, Final):
            self.last_speech = time.perf_counter()
        return event

    def reset(self):
        self.active = False


class Talk(Responder):
    def use(self, player, synthesize, on_chunk):
        self._player, self._tts, self._on_chunk = player, synthesize, on_chunk


def session(script, model=lambda m: iter(["Tokyo."])):
    sent = []
    talk = Talk(model, lambda words: (None, 0), None)

    def send(type, **fields):
        sent.append((type, fields))
        if type == "speak":  # the phone plays it at once
            voice.played(fields["id"], "started")
            voice.played(fields["id"], "done")

    voice = VoiceSession(talk, Listener(script), lambda words: (np.zeros(2400, np.float32), 24000),
                         send, lambda data: None)
    return voice, sent


def speak(voice, blocks=400, every=0.002):
    voice.start()
    for _ in range(blocks):
        voice.audio(bytes(1024))
        time.sleep(every)
        if voice.over:
            break
    voice.join(5)


def of(sent, type):
    return [fields for t, fields in sent if t == type]


def test_words_appear_live_then_the_reply_is_spoken_and_it_listens_again():
    voice, sent = session({3: (True, Partial("what is")), 8: (False, Final("what is up", "complete"))})
    speak(voice)
    assert of(sent, "heard") == [{"text": "what is", "final": False},
                                 {"text": "what is up", "final": True}]
    assert of(sent, "speak")[0]["text"] == "Tokyo."
    states = [f["state"] for f in of(sent, "voice")]
    assert states[:4] == ["listening", "thinking", "speaking", "listening"]
    assert states[-1] == "ended" and of(sent, "voice")[-1]["reason"] == "quiet"


def test_saying_stop_ends_it():
    voice, sent = session({3: (True, None), 8: (False, Final("stop", "complete"))})
    speak(voice)
    assert of(sent, "voice")[-1] == {"state": "ended", "reason": "stopped"}
    assert of(sent, "speak") == []


def test_speech_that_gives_no_words_is_admitted_aloud():
    voice, sent = session({3: (True, None), 40: (False, None)})
    speak(voice)
    assert of(sent, "speak")[0]["text"] == MISSED


def test_the_button_ends_it():
    voice, sent = session({})
    voice.start()
    voice.audio(bytes(1024))
    voice.stop()
    voice.join(5)
    assert of(sent, "voice")[-1]["reason"] == "stopped"
