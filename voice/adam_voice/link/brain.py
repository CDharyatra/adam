"""One planner for every paired phone, with a conversation of its own for each."""

from __future__ import annotations

import threading

from ..capabilities import Context, Request
from ..responder import Responder


class _Collect:
    """A player that plays nothing: the text goes back to the phone."""
    idle = True

    def __init__(self):
        self.started: list[str] = []

    def play(self, samples, text) -> None:
        self.started.append(text)

    def flush(self) -> None:
        pass


class Brain:
    def __init__(self, llm_stream, context: Context, toolbox, regions=lambda: [], record=None,
                 shared=None, words=None):
        self._llm, self._context, self._toolbox = llm_stream, context, toolbox
        self.regions, self.record, self._shared = regions, record, shared
        self.words = words
        self._lock = threading.Lock()  # one command at a time: they share the context
        self._talks: dict[str, Responder] = {}
        self._memory: dict[str, dict] = {}
        self._answers: list[dict] = []
        self._asker: dict[str, tuple] = {}
        self._source = "typed"

    def say(self, device: str, text: str, location, actions: set,
            perform=None) -> tuple[str, bool]:
        """(what to show, whether a yes or no is awaited)."""
        with self._lock:
            talk = self._talk_for(device)
            talk.use(_Collect(), lambda words: (None, 0))  # typed: nothing is spoken
            self._asker[device] = (location, actions, perform, "typed")
            talk.respond(text)
            talk.wait()
            return " ".join(talk._player.started), talk.awaiting

    def voice(self, device: str, location, actions: set, perform=None):
        """This phone's conversation, for a spoken session."""
        with self._lock:
            self._asker[device] = (location, actions, perform, "voice")
            return self._talk_for(device)

    def _talk_for(self, device: str) -> Responder:
        talk = self._talks.get(device)
        if talk is None:
            talk = self._talks[device] = Responder(
                self._llm, lambda words: (None, 0), _Collect(), toolbox=self._toolbox,
                record=lambda turn: self._note(device, turn), shared=self._shared,
                words=lambda messages: self.words(messages) if self.words else iter(()),
                prepare=lambda words: self._ready(device, words), state=self._context.state,
                contacts=self._context.contacts)
        return talk

    def _ready(self, device: str, text: str) -> None:
        """Before anything runs for these words: say who is asking, from where."""
        location, actions, perform, self._source = self._asker[device]
        point = (location[0], location[1]) if location else None
        answers = self._answers = []
        if perform:
            send = perform

            def perform(order):
                answer = send(order)
                answers.append({"order": order.get("action"),
                                "status": (answer or {}).get("status")})
                return answer
        self._context.request = Request(
            "phone", point, location[2] if location else None, words=text, actions=actions,
            memory=self._memory.setdefault(device, {}), perform=perform)

    def _note(self, device: str, turn: dict) -> None:
        if self.record:
            if self._answers:
                turn = {**turn, "phone": list(self._answers)}
            self.record({"device": f"phone {device}", "source": self._source, **turn})

    def stop(self, device: str) -> None:
        if talk := self._talks.get(device):
            talk.drop_pending()
            talk.cancel()
