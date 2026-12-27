"""One conversation on two devices: who is listening, and what carries over."""

from test_conversation import LATE, Listener, Player, Responder, run

from adam_voice.conversation import FOLLOW_UP_FRAMES, converse
from adam_voice.handover import Floor, SharedHistory
from adam_voice.listen import Final
from adam_voice.responder import Responder as Real


def test_a_phone_conversation_ends_after_a_few_quiet_seconds():
    ended = []
    player, frame = Player(), [0]

    def frames():  # nobody says anything
        for i in range(FOLLOW_UP_FRAMES + 50):
            frame[0] = i
            yield i

    converse(frames(), Listener({}), Responder(player), player, lambda e: None, lambda at: None,
             end_when_quiet=True, on_sleep=lambda: ended.append("quiet"))
    assert ended == ["quiet"] and frame[0] == FOLLOW_UP_FRAMES


def test_saying_stop_ends_a_phone_conversation():
    ended = []
    _, responder, listener, _ = run({5: (False, Final("stop", "complete"))}, barge=True,
                                    end_when_quiet=True, on_stop=lambda: ended.append("stop"))
    assert ended == ["stop"] and responder.asked == ["question"]
    assert len(listener.heard) == 6  # nothing is listened to afterwards


def test_a_muted_microphone_is_not_heard_and_the_reply_is_cut():
    player, listener = Player(), Listener({0: (False, Final("question", "complete")),
                                           30: (False, Final("not for you", "complete"))})
    responder, frame = Responder(player), [0]

    def frames():
        for i in range(60):
            frame[0] = i
            yield i

    converse(frames(), listener, responder, player, lambda e: None, lambda at: None,
             muted=lambda: frame[0] >= 10)
    assert responder.asked == ["question"] and responder.cancels == 1
    assert max(listener.heard) == 9


def test_the_floor_belongs_to_one_device_and_is_given_back(tmp_path):
    clock = [100.0]
    floor = Floor(tmp_path / "floor.json", now=lambda: clock[0])
    assert not floor.held_by_other("laptop")
    floor.take("phone")
    assert floor.held_by_other("laptop") and not floor.held_by_other("phone")
    floor.release("phone")
    assert not floor.held_by_other("laptop")
    floor.take("phone")
    clock[0] += 10  # the phone vanished without saying so
    assert not floor.held_by_other("laptop")


class Quiet:
    idle = True

    def __init__(self):
        self.started = []

    def play(self, samples, text):
        self.started.append(text)

    def flush(self):
        pass


def talker(path, seen, reply):
    def model(messages):
        seen.append([m["content"] for m in messages[1:]])
        yield reply

    return Real(model, lambda words: (None, 0), Quiet(), shared=SharedHistory(path))


def test_a_conversation_started_on_one_device_continues_on_the_other(tmp_path):
    seen = []
    laptop = talker(tmp_path / "h.json", seen, "Tokyo.")
    phone = talker(tmp_path / "h.json", seen, "About 37 million.")
    laptop.respond("what is the capital of Japan")
    laptop.wait()
    phone.respond("how many people live there")
    phone.wait()
    assert seen[-1] == ["what is the capital of Japan", "Tokyo.", "how many people live there"]


def test_an_old_conversation_is_not_carried_over(tmp_path):
    clock = [0.0]
    store = SharedHistory(tmp_path / "h.json", now=lambda: clock[0])
    store.save([{"role": "user", "content": "hi"}])
    assert store.load() != []
    clock[0] += 3600
    assert store.load() == []
