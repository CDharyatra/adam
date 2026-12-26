from adam_voice.conversation import GRACE_FRAMES, MAX_PAUSE_FRAMES, converse
from adam_voice.listen import Final, Partial


class Player:
    def __init__(self):
        self.started, self.log = [], []

    def pause(self):
        self.log.append("pause")

    def resume(self):
        self.log.append("resume")


class Responder:
    def __init__(self, player):
        self.player, self.asked, self.cancels, self.busy = player, [], 0, False

    def respond(self, text):
        self.asked.append(text)
        self.busy = True

    def cancel(self):
        self.cancels += 1
        self.busy = False


class Listener:
    """Scripted: {frame number: (active after it, event)}."""
    last_speech = 0.0

    def __init__(self, script):
        self.script, self.active, self.barging, self.resets = script, False, False, 0
        self.heard = []

    def feed(self, frame):
        self.heard.append(frame)
        self.active, event = self.script.get(frame, (self.active, None))
        return event

    def reset(self):
        self.active, self.resets = False, self.resets + 1


def run(script, frames=80, speaking=None, barge=True):
    """Frame 0 asks a question; Adam starts saying `speaking` straight after."""
    player = Player()
    responder, listener = Responder(player), Listener({0: (False, Final("question", "complete")), **script})
    events = []

    def feed():
        for i in range(frames):
            if i == 1 and speaking:
                player.started.append(speaking)
            yield i

    converse(feed(), listener, responder, player, events.append, lambda: None, barge)
    return player, responder, listener, events


LATE = GRACE_FRAMES + 5


def test_real_words_cancel_the_reply_and_become_the_next_turn():
    player, responder, _, _ = run({
        LATE: (True, None),
        LATE + 3: (True, Partial("what about Delhi")),
        LATE + 9: (False, Final("what about Delhi", "complete")),
    }, speaking="Tokyo is the capital.")
    assert player.log[0] == "pause"
    assert responder.cancels == 1
    assert responder.asked == ["question", "what about Delhi"]


def test_noise_pauses_then_resumes():
    player, responder, _, _ = run({LATE: (True, None), LATE + 4: (False, None)},
                                  speaking="Tokyo is the capital.")
    assert player.log == ["pause", "resume"]
    assert responder.cancels == 0


def test_backchannel_and_own_voice_do_not_interrupt():
    for words in ("Mm yeah.", "is the capital"):
        player, responder, _, events = run({
            LATE: (True, None),
            LATE + 3: (True, Partial(words)),
            LATE + 6: (False, Final(words, "complete")),
        }, speaking="Tokyo is the capital.")
        assert responder.cancels == 0 and responder.asked == ["question"], words
        assert player.log[-1] == "resume", words
        assert events == [Final("question", "complete")], words


def test_stop_cancels_without_a_new_reply():
    _, responder, _, _ = run({LATE: (True, None), LATE + 3: (True, Partial("Stop.")),
                              LATE + 9: (False, Final("Stop.", "complete"))},
                             speaking="A long story follows.")
    assert responder.cancels == 1
    assert responder.asked == ["question"]


def test_long_speech_without_words_gives_up_and_resumes():
    player, _, listener, _ = run({LATE: (True, None)}, frames=LATE + MAX_PAUSE_FRAMES + 5,
                                 speaking="Tokyo.")
    assert player.log == ["pause", "resume"]
    assert listener.resets == 1


def test_first_half_second_of_playback_cannot_be_interrupted():
    _, _, listener, _ = run({}, speaking="Tokyo.")
    assert listener.heard == [0, *range(1 + GRACE_FRAMES, 80)]


def test_without_barge_in_the_microphone_is_ignored_while_speaking():
    _, _, listener, _ = run({}, speaking="Tokyo.", barge=False)
    assert listener.heard == [0]
