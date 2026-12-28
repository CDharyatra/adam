"""Following what is being talked about, across turns. The model is never needed here."""

import pytest

from adam_voice.capabilities import Context, load
from adam_voice.link.brain import Brain
from adam_voice.state import State
from adam_voice.store import Store

ACTIONS = {"open_app", "open_link", "media", "find_contact", "call", "whatsapp"}
PEOPLE = {"priya": "Priya Kumar", "asha": "Asha Rao"}


class Talk:
    def __init__(self, tmp_path, model=()):
        self.orders, self.turns, self.clock = [], [], 1000.0
        self.state = State(tmp_path / "context.bin", now=lambda: self.clock)
        context = Context(Store(tmp_path / "a.db"), state=self.state)
        replies = list(model)

        def llm(messages):
            assert replies, f"the model was asked about {messages[-1]['content']!r}"
            yield replies.pop(0)

        self.brain = Brain(llm, context, load(context), record=self.turns.append)

    def perform(self, order):
        self.orders.append(order)
        name = order.get("name", "").lower()
        if order["action"] == "find_contact":
            if name == "rahul":
                return {"status": "ambiguous", "options": ["Rahul Das", "Rahul Sen"]}
            full = [p for p in [*PEOPLE.values(), "Rahul Das", "Rahul Sen"] if p.lower() == name]
            label = full[0] if full else PEOPLE.get(name)
            return {"status": "found", "label": label} if label else {"status": "missing"}
        return {"status": {"whatsapp": "opened", "call": "calling"}.get(order["action"], "opened")}

    def say(self, words):
        return self.brain.say("p1", words, None, ACTIONS, self.perform)[0]

    def sent(self):
        return [(o["name"], o["text"]) for o in self.orders if o["action"] == "whatsapp"]


def test_the_message_is_asked_for_then_filled_in(tmp_path):
    talk = Talk(tmp_path)
    talk.say("Open WhatsApp.")
    assert talk.say("Send a message to Priya.") == "What should I say to Priya Kumar?"
    reply = talk.say("I'll be 10 minutes late.")
    assert reply == "It's ready in Priya Kumar's chat on WhatsApp. Just tap send."
    assert talk.sent() == [("Priya Kumar", "I'll be 10 minutes late.")]


@pytest.mark.parametrize("words", [
    "Send a message to Priya saying I'll be late", "message Priya I'll be late",
    "tell Priya that I'll be late", "send Priya a message saying I'll be late",
    "send a message on WhatsApp to Priya saying I'll be late",
    "WhatsApp Priya that I'll be late", "can you text Priya saying I'll be late",
])
def test_everything_in_one_go(tmp_path, words):
    talk = Talk(tmp_path)
    assert "Just tap send" in talk.say(words)
    assert talk.sent() == [("Priya Kumar", "I'll be late")]


@pytest.mark.parametrize("words", ["leave it", "Cancel that.", "never mind"])
def test_changing_my_mind_drops_the_task(tmp_path, words):
    talk = Talk(tmp_path)
    talk.say("message Priya")
    assert talk.say(words) == "Okay, I left it."
    assert talk.state.task() is None and talk.sent() == []


def test_a_question_in_between_is_answered_then_the_task_returns(tmp_path):
    talk = Talk(tmp_path, model=["It's five o'clock."])
    talk.say("message Priya")
    reply = talk.say("what's the time?")
    assert reply == "It's five o'clock. So, what should I tell Priya Kumar?"
    talk.say("see you soon")
    assert talk.sent() == [("Priya Kumar", "see you soon")]


@pytest.mark.parametrize("answer,chosen", [
    ("the second one", "Rahul Sen"), ("Das", "Rahul Das"), ("Rahul Sen", "Rahul Sen"),
])
def test_two_matches_ask_which(tmp_path, answer, chosen):
    talk = Talk(tmp_path)
    assert talk.say("message Rahul that I am here") == "Which one: Rahul Das or Rahul Sen?"
    talk.say(answer)
    assert talk.sent() == [(chosen, "I am here")]


def test_message_her_means_the_person_just_mentioned(tmp_path):
    talk = Talk(tmp_path)
    assert talk.say("call Priya") == "Call Priya Kumar?"
    talk.say("no")
    assert talk.say("actually, message her instead") == "What should I say to Priya Kumar?"


def test_after_a_long_gap_it_asks_before_carrying_on(tmp_path):
    talk = Talk(tmp_path)
    talk.say("message Priya")
    talk.clock += 5 * 60
    assert talk.say("I'm on my way") == "Still want to message Priya Kumar?"
    assert talk.sent() == []
    assert talk.say("yes") == "What should I say to Priya Kumar?"


def test_new_conversation_forgets(tmp_path):
    talk = Talk(tmp_path)
    talk.say("message Priya")
    assert talk.say("forget that") == "Okay, I've forgotten it."
    assert talk.state.task() is None and talk.state.person() is None


def test_a_half_hour_of_silence_forgets_and_removes_the_file(tmp_path):
    talk = Talk(tmp_path)
    talk.say("message Priya")
    talk.clock += 31 * 60
    assert talk.state.task() is None and not (tmp_path / "context.bin").exists()


def test_the_record_is_not_readable_on_disk(tmp_path):
    talk = Talk(tmp_path)
    talk.say("message Priya")
    assert b"Priya" not in (tmp_path / "context.bin").read_bytes()


def test_logs_have_no_message_text_or_names(tmp_path):
    talk = Talk(tmp_path)
    talk.say("message Priya")
    talk.say("the secret party is on Sunday")
    talk.say("send Asha a message saying bring cake")
    logged = str(talk.turns)
    for word in ("Priya", "Asha", "party", "cake"):
        assert word not in logged
    assert [t["calls"][0]["tool"] for t in talk.turns] == ["message"] * 3
    assert talk.turns[0]["context"]["missing"] == "text"
    assert "answering: text" in talk.turns[1]["context"]["used"]


def test_history_keeps_no_message_text(tmp_path):
    talk = Talk(tmp_path)
    talk.say("message Priya saying bring cake")
    assert "cake" not in str(talk.brain.voice("p1", None, ACTIONS).history)


@pytest.mark.parametrize("words", ["what's the capital of France?", "who is Ada Lovelace",
                                   "how far is the moon?"])
def test_a_general_question_is_not_sent_as_the_message(tmp_path, words):
    talk = Talk(tmp_path, model=["Some answer."])
    talk.say("message Priya")
    assert talk.say(words).endswith("So, what should I tell Priya Kumar?")
    assert talk.sent() == []


@pytest.mark.parametrize("words,text", [
    ("where are you?", "where are you?"), ("what time are we meeting", "what time are we meeting"),
    ("say what's the plan", "what's the plan"), ("bol do main late hoon", "main late hoon"),
])
def test_a_question_meant_for_them_is_the_message(tmp_path, words, text):
    talk = Talk(tmp_path)
    talk.say("message Priya")
    talk.say(words)
    assert talk.sent() == [("Priya Kumar", text)]


@pytest.mark.parametrize("words", ["leave it", "never mind", "cancel that"])
def test_leave_it_with_nothing_open_does_nothing(tmp_path, words):
    talk = Talk(tmp_path)
    assert talk.say(words) == "Okay."
    assert talk.orders == []
