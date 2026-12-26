import numpy as np

from adam_voice.listen import Final, Listener, Partial
from adam_voice.turns import TurnDetector, TurnSettings

FRAME = np.zeros(512, np.float32)


class FakeVad:
    def __init__(self, probabilities):
        self.probabilities = iter(probabilities)

    def feed(self, frame):
        return next(self.probabilities)

    def reset(self):
        pass


class FakeStt:
    def __init__(self, words):
        self.words, self.samples = words, 0

    def start(self):
        self.samples = 0

    def feed(self, audio):
        self.samples += len(audio)
        return self.words if self.samples > 10 * 512 else ""

    def finish(self):
        return self.words


def listen(words, probabilities):
    listener = Listener(FakeVad(probabilities),
                        TurnDetector(lambda audio: 1.0, TurnSettings()), FakeStt(words))
    return [e for _ in probabilities if (e := listener.feed(FRAME))]


def test_partial_once_per_change_then_final():
    events = listen("hello there", [0.9] * 30 + [0.0] * 10)
    assert events == [Partial("hello there"), Final("hello there", "complete")]


def test_empty_transcript_is_dropped():
    assert listen("", [0.9] * 30 + [0.0] * 10) == []
