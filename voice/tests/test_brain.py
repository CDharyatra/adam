"""A phone's words go through the same planner, as that phone."""

from adam_voice.capabilities import Context, load
from adam_voice.link.brain import Brain
from adam_voice.store import Store
from adam_voice.tools import ToolCall


def make(tmp_path, *replies):
    queue, started = list(replies), []
    context = Context(Store(tmp_path / "a.db"), apps={"notepad": {"open": "notepad.exe"},
                      "youtube": {"open": "x", "url": "https://youtube.com"}},
                      start=started.append, timeout=0.0)

    def llm(messages):
        yield from queue.pop(0)

    return Brain(llm, context, load(context)), context, started


def test_a_typed_question_is_answered(tmp_path):
    brain, _, _ = make(tmp_path, ["It is ", "seven."])
    assert brain.say("p1", "what time is it", None, set()) == ("It is seven.", False)


def test_the_request_knows_the_phone_and_where_it_is(tmp_path):
    brain, context, _ = make(tmp_path, ["Ok."])
    brain.say("p1", "hi there", (1.0, 2.0, 30), set())
    assert (context.request.device, context.request.location, context.request.words) == (
        "phone", (1.0, 2.0), "hi there")


def test_the_phone_is_not_told_something_opened_before_the_app_can_open_it(tmp_path):
    brain, _, started = make(tmp_path, [ToolCall("open", {"name": "youtube"})])
    text, _ = brain.say("p1", "open youtube", None, set())
    assert "can't open things on your phone yet" in text and started == []


def test_on_my_laptop_runs_on_the_laptop(tmp_path):
    brain, _, started = make(tmp_path, [ToolCall("open", {"name": "notepad"})])
    brain.say("p1", "open notepad on my laptop", None, set())
    assert started == ["notepad.exe"]


def test_each_phone_has_its_own_conversation_and_questions(tmp_path):
    brain, context, _ = make(tmp_path, [ToolCall("remember", {"text": "milk"})],
                             [ToolCall("forget_note", {"about": "milk"})], ["Hello."])
    brain.say("p1", "remember milk", None, set())
    text, awaiting = brain.say("p1", "forget the milk note", None, set())
    assert awaiting and text == "Delete the note: milk?"
    assert brain.say("p2", "yes", None, set()) == ("Hello.", False)  # not p2's question
    assert context.store.notes()
    assert brain.say("p1", "yes", None, set()) == ("Deleted.", False)


def test_every_turn_is_recorded_with_what_was_called_and_what_it_returned(tmp_path):
    turns = []
    brain, _, _ = make(tmp_path, [ToolCall("open", {"name": "youtube"})], ["It is open."])
    brain.record = turns.append
    brain.say("p1", "open youtube", None, set())
    brain.say("p1", "check again", None, set())
    assert [t["said"] for t in turns] == ["open youtube", "check again"]
    assert turns[0]["device"] == "phone p1"
    assert turns[0]["calls"] == [{"tool": "open", "arguments": {"name": "youtube"},
                                  "result": turns[0]["reply"]}]
    assert "can't open things" in turns[0]["reply"]
    assert turns[1]["calls"] == [] and turns[1]["reply"] == "It is open."
