from adam_voice.__main__ import TAIL_FRAMES, converse
from adam_voice.listen import Final


class Listener:
    last_speech = 0.0

    def __init__(self):
        self.heard, self.resets = [], 0

    def feed(self, frame):
        self.heard.append(frame)
        return Final("hi", "complete") if frame == 0 else None

    def reset(self):
        self.resets += 1


class Responder:
    def __init__(self):
        self.asked, self.left = [], 0

    def respond(self, text):
        self.asked.append(text)
        self.left = 5

    @property
    def busy(self):
        self.left -= 1
        return self.left >= 0


def test_microphone_is_ignored_while_adam_speaks_and_just_after():
    listener, responder = Listener(), Responder()
    converse(range(40), listener, responder, lambda event: None, lambda: None)
    assert responder.asked == ["hi"]
    assert listener.heard == [0, *range(1 + 5 + TAIL_FRAMES, 40)]
    assert listener.resets == 1
