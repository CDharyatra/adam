"""The responder and talking loop with tools."""

from adam_voice.conversation import converse
from adam_voice.listen import Final
from adam_voice.responder import Responder
from adam_voice.tools import Confirm, ToolCall
from test_conversation import Listener, Player
from test_conversation import Responder as FakeResponder
from test_responder import InstantPlayer, synthesize


class Box:
    def __init__(self, result="Done it."):
        self.result, self.calls = result, []

    def specs(self):
        return [{"type": "function"}]

    def run(self, call, said=None):
        self.calls.append(call)
        return self.result


def make(box, *replies):
    """replies: one list of stream items per model request."""
    queue, seen = list(replies), []

    def llm(messages):
        seen.append(messages)
        yield from queue.pop(0)

    player = InstantPlayer()
    return Responder(llm, synthesize, player, toolbox=box), player, seen


def say(responder, text):
    responder.respond(text)
    responder.wait()


def test_a_tool_call_runs_and_its_result_is_spoken_and_remembered():
    box = Box("Opening spotify.")
    responder, player, seen = make(box, [ToolCall("open", {"name": "spotify"})], ["Sure."])
    say(responder, "open spotify")
    assert player.started == ["Opening spotify."] and len(box.calls) == 1
    say(responder, "thanks")
    roles = [m["role"] for m in seen[1]]
    assert roles == ["system", "user", "assistant", "tool", "user"]
    assert seen[1][2]["tool_calls"][0]["function"]["name"] == "open"


def test_a_question_first_and_yes_does_it_without_the_model():
    done = []
    box = Box(Confirm("Delete the note?", lambda: done.append(True) or "Deleted."))
    responder, player, seen = make(box, [ToolCall("forget_note", {"about": "x"})])
    say(responder, "forget x")
    assert player.started == ["Delete the note?"] and done == [] and responder.awaiting
    say(responder, "Yes, please.")
    assert done == [True] and player.started == ["Deleted."] and len(seen) == 1
    assert not responder.awaiting


def test_anything_but_a_clear_yes_leaves_it_alone():
    for reply, answer in (("No.", []), ("Yes, but don't.", ["Okay."]), ("What time is it?", ["Seven."])):
        done = []
        box = Box(Confirm("Delete the note?", lambda: done.append(True) or "Deleted."))
        responder, _, _ = make(box, [ToolCall("forget_note", {})], answer)
        say(responder, "forget x")
        say(responder, reply)
        assert done == [] and not responder.awaiting, reply


def test_yes_is_too_late_after_twenty_seconds_or_after_stop():
    for expire in (lambda r: setattr(r, "pending_until", 0.0), lambda r: r.drop_pending()):
        done = []
        box = Box(Confirm("Delete?", lambda: done.append(True) or "Deleted."))
        responder, _, _ = make(box, [ToolCall("forget_note", {})], ["Okay."])
        say(responder, "forget x")
        expire(responder)
        say(responder, "yes")
        assert done == []


def test_yes_to_a_question_is_not_dismissed_as_a_murmur():
    player = Player()
    responder = FakeResponder(player)
    responder.awaiting = True
    listener = Listener({0: (False, Final("forget x", "complete")),
                         20: (False, Final("Yes.", "complete"))})

    def frames():
        for i in range(30):
            if i == 1:
                player.started.append("Delete the note?")
            yield i

    converse(frames(), listener, responder, player, lambda e: None, lambda at: None)
    assert responder.asked == ["forget x", "Yes."]


def test_a_due_timer_is_announced_even_while_asleep_and_can_be_stopped():
    player = Player()
    responder, listener, woke = FakeResponder(player), Listener({}), []
    due = iter([[], ["Your timer is up."]])

    class Deaf:
        def feed(self, frame):
            return False

        def reset(self):
            pass

    converse(iter(range(5)), listener, responder, player, lambda e: None, lambda at: None,
             wake=Deaf(), alerts=lambda: next(due, []), on_wake=lambda: woke.append(True))
    assert responder.announced == ["Your timer is up."] and listener.heard == [2, 3, 4]
