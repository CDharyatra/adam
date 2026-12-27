from adam_voice.conversation import FOLLOW_UP_FRAMES, REPLAY_FRAMES, converse, strip_wake
from adam_voice.listen import Final
from test_conversation import Listener, Player, Responder, Spotter


def run(script, frames, wake, reply_frames=0, **extra):
    """reply_frames: how long each reply takes to finish."""
    player = Player()
    responder, listener = Responder(player), Listener(script)
    slept, woke = [], []

    def feed():
        busy_for = 0
        for i in range(frames):
            busy_for = busy_for + 1 if responder.busy else 0
            if busy_for > reply_frames:
                responder.busy = False
            yield i

    converse(feed(), listener, responder, player, lambda e: None, lambda at: None, wake=wake,
             on_wake=lambda: woke.append(True), on_sleep=lambda: slept.append(True), **extra)
    return responder, listener, woke, slept


def test_nothing_is_transcribed_until_the_wake_word():
    responder, listener, woke, _ = run({0: (False, Final("private talk", "complete"))}, 200, Spotter())
    assert listener.heard == [] and responder.asked == [] and woke == []


def test_the_audio_just_before_waking_is_replayed():
    _, listener, woke, _ = run({}, 120, Spotter(100))
    assert listener.heard == list(range(101 - REPLAY_FRAMES, 120)) and woke == [True]


def test_wake_phrase_is_cut_from_the_first_question_only():
    later = "Tell me about Adam Smith."
    responder, _, _, _ = run({
        105: (False, Final("Hey, Adam, what time is it?", "complete")),
        130: (False, Final(later, "complete")),
    }, 160, Spotter(100))
    assert responder.asked == ["what time is it?", later]


def test_the_wake_phrase_alone_is_not_answered():
    responder, _, _, slept = run({105: (False, Final("Hey Adam.", "complete"))}, 130, Spotter(100))
    assert responder.asked == [] and slept == []


def test_eight_quiet_seconds_put_it_back_to_sleep():
    _, listener, _, slept = run({}, 100 + FOLLOW_UP_FRAMES + 50, Spotter(100))
    assert slept == [True]
    assert listener.heard[-1] <= 101 + FOLLOW_UP_FRAMES


def test_the_quiet_time_starts_after_the_reply():
    _, listener, _, slept = run({105: (False, Final("question", "complete"))},
                                105 + 300 + FOLLOW_UP_FRAMES - 10, Spotter(100), reply_frames=300)
    assert slept == []


def test_the_talk_key_wakes_it_without_replaying():
    presses = iter([False] * 50 + [True])
    _, listener, woke, _ = run({}, 60, Spotter(), key_pressed=lambda: next(presses, False))
    assert listener.heard == list(range(50, 60)) and woke == [True]


def test_strip_wake():
    assert strip_wake("Hey Adam, what's up?") == "what's up?"
    assert strip_wake("Okay hey Atom open it.") == "open it."
    assert strip_wake("Hey.") == "" and strip_wake("Adam.") == ""
    assert strip_wake("What time is it?") == "What time is it?"
    assert strip_wake("Can you tell me who Adam was?") == "Can you tell me who Adam was?"
