"""The laptop's copy of the contacts: names by sound, choices, forgetting, unpairing."""

import pytest

from adam_voice.capabilities import Context, load
from adam_voice.contacts import Contacts, sound
from adam_voice.link.brain import Brain
from adam_voice.state import State
from adam_voice.store import Store

PEOPLE = [{"name": "Dipika Example", "number": "+919800000001"},
          {"name": "Rahul Das", "number": "+919800000002"},
          {"name": "Rahul Sen", "number": "+919800000003"},
          {"name": "Local Only", "number": "9800000004"}]


@pytest.mark.parametrize("spelling", ["Deepika", "Dipika", "Dipeeka", "deepika"])
def test_the_same_sound(spelling):
    assert sound(spelling) == sound("Dipika")


def test_different_names_stay_different():
    assert len({sound(n) for n in ("Dipika", "Sara", "Ravi", "Rahul", "Neha", "Nisha")}) == 6


def book(tmp_path, people=PEOPLE):
    contacts = Contacts(tmp_path / "contacts.bin")
    contacts.update("phone1", people)
    return contacts


def test_a_name_is_found_by_sound(tmp_path):
    assert book(tmp_path).match("Deepika") == ["Dipika Example"]


def test_a_full_name_beats_a_part(tmp_path):
    contacts = book(tmp_path)
    assert contacts.match("rahul sen") == ["Rahul Sen"]
    assert contacts.match("Rahul") == ["Rahul Das", "Rahul Sen"]


def test_stored_encrypted(tmp_path):
    book(tmp_path)
    raw = (tmp_path / "contacts.bin").read_bytes()
    assert b"Rahul" not in raw and b"9800000001" not in raw


def test_a_new_list_replaces_the_old_one(tmp_path):
    contacts = book(tmp_path)
    contacts.update("phone1", [{"name": "Rahul Sen", "number": "+919800000009"}])
    assert contacts.people() == [("Rahul Sen", "+919800000009")]


def test_refusing_access_on_the_phone_removes_the_copy(tmp_path):
    contacts = book(tmp_path)
    contacts.update("phone1", [])
    assert contacts.people() == [] and not (tmp_path / "contacts.bin").exists()


def test_unpairing_removes_only_that_phone(tmp_path):
    contacts = book(tmp_path)
    contacts.update("phone2", [{"name": "Asha", "number": ""}])
    contacts.drop("phone1")
    assert [n for n, _ in contacts.people()] == ["Asha"]


def test_forgotten_contacts_do_not_come_back(tmp_path):
    contacts = book(tmp_path)
    contacts.forget()
    contacts.update("phone1", PEOPLE)
    assert contacts.people() == []
    contacts.share_again()
    contacts.update("phone1", PEOPLE)
    assert len(contacts.people()) == 4


def test_no_country_code_is_no_number(tmp_path):
    assert book(tmp_path).number("Local Only") == ""


class Talk:
    def __init__(self, tmp_path):
        self.orders, self.opened = [], []
        context = Context(Store(tmp_path / "a.db"), state=State(None), start=self.opened.append,
                          contacts=book(tmp_path))

        def llm(messages):
            raise AssertionError("the model was asked")
            yield

        self.context = context
        self.brain = Brain(llm, context, load(context))

    def say(self, words, phone=True):
        def perform(order):
            self.orders.append(order)
            if order["action"] == "find_contact":
                return {"status": "found", "label": order["name"]}
            return {"status": "opened"}
        actions = {"find_contact", "whatsapp", "call"}
        return self.brain.say("p1", words, None, actions if phone else set(),
                              perform if phone else None)[0]

    def sent(self):
        return [o["name"] for o in self.orders if o["action"] == "whatsapp"]


def test_shree_reaches_shri(tmp_path):
    talk = Talk(tmp_path)
    assert "Dipika Example" in talk.say("message Deepika that I'm here")
    assert talk.sent() == ["Dipika Example"]


def test_the_choice_is_remembered_and_can_be_changed(tmp_path):
    talk = Talk(tmp_path)
    assert talk.say("message Rahul that hi").startswith("Which one")
    talk.say("the second one")
    talk.say("new conversation")
    talk.say("message Rahul that hello")
    talk.say("no, the other Rahul")
    talk.say("new conversation")
    talk.say("message Rahul that bye")
    assert talk.sent() == ["Rahul Sen", "Rahul Sen", "Rahul Das", "Rahul Das"]


@pytest.mark.parametrize("words", ["open Deepika's chat", "open my chat with Deepika",
                                   "open the WhatsApp chat with Deepika"])
def test_open_a_chat_with_nothing_written(tmp_path, words):
    talk = Talk(tmp_path)
    assert "opened" in talk.say(words).lower()
    assert talk.orders[-1] == {"action": "whatsapp", "name": "Dipika Example", "text": ""}


def test_forget_my_contacts(tmp_path):
    talk = Talk(tmp_path)
    assert "deleted" in talk.say("forget my contacts")
    assert talk.context.contacts.people() == []
