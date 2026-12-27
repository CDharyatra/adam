import numpy as np

from adam_voice.conversation import GRACE_FRAMES, MAX_PAUSE_FRAMES, converse, is_stop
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
        self.awaiting, self.announced = False, []

    def announce(self, text):
        self.announced.append(text)
        self.busy = True

    def drop_pending(self):
        self.awaiting = False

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


def run(script, frames=80, speaking=None, barge=True, **extra):
    """Frame 0 asks a question; Adam starts saying `speaking` straight after."""
    player = Player()
    responder, listener = Responder(player), Listener({0: (False, Final("question", "complete")), **script})
    events = []

    def feed():
        for i in range(frames):
            if i == 1 and speaking:
                player.started.append(speaking)
            yield i

    converse(feed(), listener, responder, player, events.append, lambda at: None, barge, **extra)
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


def test_stop_missed_by_the_cleaned_audio_is_found_in_the_raw_audio():
    _, responder, _, _ = run({LATE: (True, None), LATE + 4: (False, None)},
                             speaking="Tokyo is huge.", recheck=lambda: "is huge stop")
    assert responder.cancels == 1 and responder.asked == ["question"]


def test_a_stop_that_adam_said_itself_does_not_count():
    player, responder, _, _ = run({LATE: (True, None), LATE + 4: (False, None)},
                                  speaking="The train does not stop here.",
                                  recheck=lambda: "does not stop here")
    assert responder.cancels == 0 and player.log == ["pause", "resume"]


def test_stop_with_a_few_extra_words_gets_no_reply():
    for words in ("No stop.", "Adam, stop please."):
        _, responder, _, _ = run({LATE: (True, None), LATE + 3: (False, Final(words, "complete"))},
                                 speaking="A long story follows.")
        assert responder.cancels == 1 and responder.asked == ["question"], words


def test_the_key_stops_the_reply():
    presses = iter([False] * LATE + [True])
    _, responder, _, _ = run({}, speaking="Tokyo.", key_pressed=lambda: next(presses, False))
    assert responder.cancels == 1 and not responder.busy


def test_reply_done_reports_when_the_question_ended():
    player = Player()
    responder, listener, seen = Responder(player), Listener({0: (False, Final("q", "complete"))}), []
    listener.last_speech = 12.5

    def frames():
        yield 0
        listener.last_speech = 99.0  # later sounds must not move the reference point
        responder.busy = False
        yield 1

    converse(frames(), listener, responder, player, lambda e: None, seen.append)
    assert seen == [12.5]


def test_debug_notes_show_what_was_picked_up_while_speaking():
    notes = []
    speech = {LATE: 0.9, LATE + 1: 0.9, LATE + 2: 0.9}

    class Scored(Listener):

        def feed(self, frame):
            self.speech = speech.get(frame, 0.0)
            return super().feed(frame)

    player = Player()
    responder = Responder(player)
    listener = Scored({0: (False, Final("question", "complete")),
                       LATE + 10: (True, None), LATE + 14: (False, None)})

    audio = [np.full(4, 0.25 if i in speech else 0.0, np.float32) for i in range(LATE + 20)]
    number = {id(frame): i for i, frame in enumerate(audio)}
    feed = listener.feed
    listener.feed = lambda frame: feed(number[id(frame)])  # the fake scripts by frame number

    def frames():
        for i, frame in enumerate(audio):
            if i == 1:
                player.started.append("Tokyo.")
            yield frame

    converse(frames(), listener, responder, player, lambda e: None, lambda at: None,
             recheck=lambda: "", note=notes.append)
    assert notes[0].startswith("speech 96 ms, loudness 0.25")
    assert "paused" in notes[1] and "second look heard nothing" in notes[2]


def test_asking_to_stop_in_a_sentence_also_gets_no_reply():
    for said in ("I want you to stop now.", "I told you to stop.", "Can you stop?"):
        assert is_stop(said), said
    for said in ("Stop the timer.", "I want to know where the train stops.", "I want you to."):
        assert not is_stop(said), said


class Spotter:
    def __init__(self, *at):
        self.at, self.seen, self.resets = set(at), 0, 0

    def feed(self, frame):
        self.seen += 1
        return frame in self.at

    def reset(self):
        self.resets += 1


def test_spotted_stop_cancels_even_before_the_recogniser_has_words():
    _, responder, listener, _ = run({}, speaking="Tokyo is huge.", spotter=Spotter(3))
    assert responder.cancels == 1 and responder.asked == ["question"]


def test_a_misheard_word_after_a_spotted_stop_is_not_answered():
    _, responder, _, events = run({LATE: (True, None), LATE + 5: (False, Final("Top.", "complete"))},
                                  speaking="Tokyo.", spotter=Spotter(LATE + 2))
    assert responder.cancels == 1 and responder.asked == ["question"]


def test_a_new_question_after_stop_is_still_answered():
    said = "Stop, tell me about Jaipur."
    _, responder, _, _ = run({LATE: (True, None), LATE + 9: (False, Final(said, "complete"))},
                             speaking="Tokyo.", spotter=Spotter(LATE + 2))
    assert responder.asked == ["question", said]


def test_spotter_is_ignored_while_adam_says_stop_itself():
    _, responder, _, _ = run({}, speaking="The train does not stop here.", spotter=Spotter(3))
    assert responder.cancels == 0
