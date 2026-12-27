"""A pause in the middle of a sentence is not the end of it."""

import numpy as np

from adam_voice.listen import HOLD_FRAMES, Final, Listener, Partial
from adam_voice.turns import End, Start

FRAME = np.zeros(512, np.float32)


class Vad:
    def feed(self, frame):
        return 0.0

    def reset(self):
        pass


class Detector:
    barging = False

    def __init__(self, script):
        self.script, self.n = script, 0

    def feed(self, frame, speech):
        self.n += 1
        return self.script.get(self.n)

    def reset(self):
        pass


class Stt:
    def __init__(self, texts):
        self.texts = list(texts)

    def start(self):
        pass

    def feed(self, audio):
        return ""

    def finish(self):
        return self.texts.pop(0)


def run(script, texts, frames):
    listener = Listener(Vad(), Detector(script), Stt(texts))
    return [(i, e) for i in range(1, frames + 1) if isinstance(e := listener.feed(FRAME), Final)]


def turns(*spans):
    script = {}
    for start, end in spans:
        script[start], script[end] = Start(FRAME), End("complete")
    return script


def test_a_sentence_broken_by_a_pause_arrives_whole():
    events = run(turns((1, 5), (30, 40)), ["What is the capital of", "the country France"], 80)
    assert [(i, e.text) for i, e in events] == [(40, "What is the capital of the country France")]


def test_a_dangling_sentence_nobody_finishes_is_still_delivered():
    events = run(turns((1, 5)), ["who are you talking to"], HOLD_FRAMES + 20)
    assert [(i, e.text) for i, e in events] == [(5 + HOLD_FRAMES, "who are you talking to")]


def test_a_finished_sentence_is_not_held():
    events = run(turns((1, 5)), ["open YouTube"], 10)
    assert [(i, e.text) for i, e in events] == [(5, "open YouTube")]
