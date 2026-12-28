"""Turns one user utterance into speech: the LLM and TTS run side by side."""

from __future__ import annotations

import json
import queue
import re
import threading
import time
from collections.abc import Callable
from datetime import datetime

from . import dialog
from .splitter import ClauseSplitter
from .tools import Confirm, ToolCall, is_no, is_yes, remark

SYSTEM = (
    "You are Adam, a voice assistant running on the user's own laptop. Reply in one to three "
    "short spoken sentences, without lists or markdown. Answer questions, including how-to "
    "questions, directly from your knowledge and do not mention your limits. "
    "The transcript may contain recognition mistakes. "
)
NO_TOOLS = (
    "You have no tools, so if the user tells you to operate the laptop (open an app, set a "
    "timer, send a message, play media), say you cannot do that yet and never claim it was done."
)
TOOLS = (
    "You act on the user's laptop and phone only through the tools. Call a tool only when the user asks for that "
    "action; if a needed detail is missing, ask for it. Never claim you did something without "
    "calling a tool for it. To do several things, call several tools at once. "
    "If any part of a request has no tool, call unsupported for that part. "
    "You cannot send messages or email yet."
)
_THEN = re.compile(r"(?P<first>.+?),? and (?:then )?(?P<second>(?:call|ring|message|text|tell|open|"
                   r"play|pause|set)\b.+?),? (?:after that|afterwards)[\s.!?]*"
                   r"|(?P<one>.+?),? and then (?P<two>(?:call|ring|message|text|tell|open|play|"
                   r"pause|set)\b.+?)[\s.!?]*", re.IGNORECASE)


def two(text: str, intercept) -> list:
    """Two plain requests said as one, when each is understood on its own."""
    if not (found := _THEN.fullmatch(text.strip())):
        return []
    first, second = (intercept(found[a] or found[b]) for a, b in (("first", "one"),
                                                                  ("second", "two")))
    return first + second if first and second else []


CONFIRM_S = 120  # how long a yes counts
MAX_STEPS = 5
FAILED = "Sorry, my language model is not responding."
_DONE = object()
# words about reaching a person: never written to the logs
_PERSONAL = re.compile(r"\b(message|text|whatsapp|e?-?mail|call|ring|sms|tell)\b", re.IGNORECASE)
PRIVATE = "(about a person or a message: not logged)"
# words that say something was done: without a tool call, nothing was
CLAIM = re.compile(
    r"\bI(?:'ve| have)(?: now| just)? (?:noted|saved|set|added|sent|scheduled|created|deleted|"
    r"reminded|recorded)\b|\bI(?:'ll| will) (?:remember|remind|note|save|send)\b", re.IGNORECASE)
NOTHING_DONE = "I haven't saved or changed anything. Ask me to if you want me to."
_QUESTION = re.compile(r"^\W*(?:(?:hey|ok|okay|so|and) (?:adam\W+)?)?(?:who|what|why|how|where|when|"
                       r"which|tell me|explain|can you (?:explain|tell me))\b", re.IGNORECASE)
# "... and then <do something>": each such part needs a call of its own
_PARTS = re.compile(
    r"\s+(?:and then|and|then)\s+(?=(?:like|comment|share|subscribe|type|write|search|find|play|"
    r"send|message|call|skip|pause|open|close|delete|download|upload|post|reply|follow|save|add|"
    r"turn|set)\b)", re.IGNORECASE)
# words that ask for something to be done: a reply to these without a tool call did nothing
COMMAND = re.compile(
    r"^\W*(?:(?:hey|ok|okay) adam\W+)?(?:(?:can|could|would) you )?(?:please )?"
    r"(?:open|launch|close|play|pause|resume|skip|stop|mute|set|remind|remember|forget|delete|save|"
    r"add|remove|create|call|message|send|search|find|take|start|turn|in )\b", re.IGNORECASE)


class Responder:
    def __init__(self, llm_stream, synthesize, player, on_chunk: Callable[[str], None] = None,
                 keep_turns: int = 8, toolbox=None, record: Callable[[dict], None] = None,
                 shared=None, prepare: Callable[[str], None] = None, words=None, state=None, contacts=None):
        self._llm, self._tts, self._player = llm_stream, synthesize, player
        self._on_chunk = on_chunk or (lambda text: None)
        self._keep, self._toolbox = keep_turns, toolbox
        self._record = record
        self._words = words  # the model with no tools, for a question it tried to act on
        self._state = state  # the structured record, to read each sentence against
        self._contacts = contacts
        self._turn = dialog.Turn()
        self._shared = shared  # the conversation as the other device left it
        self._prepare = prepare or (lambda text: None)  # says who is asking, before anything runs
        self._pending: Confirm | None = None
        self._rest: tuple[list, str] = ([], "")  # steps waiting for that yes
        self.pending_until = 0.0
        self._generation = 0
        self._worker: threading.Thread | None = None
        self.history: list[dict] = []
        self.unanswered: str | None = None  # cut off before anything was said
        self.marks: dict[str, float] = {}  # perf_counter times for the last reply

    def use(self, player, synthesize, on_chunk: Callable[[str], None] = None) -> None:
        """Speak somewhere else from now on. The conversation itself stays."""
        self.cancel()
        self.wait()
        self._player, self._tts = player, synthesize
        self._on_chunk = on_chunk or (lambda text: None)

    @property
    def busy(self) -> bool:
        return bool(self._worker and self._worker.is_alive()) or not self._player.idle

    @property
    def awaiting(self) -> bool:
        """A question is waiting for a yes or no."""
        return bool(self._pending) and time.monotonic() < self.pending_until

    def drop_pending(self) -> None:
        self._pending = None

    def announce(self, text: str) -> None:
        """Say something nobody asked for, such as a timer going off."""
        self.cancel()
        self.wait()
        self._player.started.clear()
        self.marks = {}
        self._worker = threading.Thread(target=self._say, args=(text, self._generation), daemon=True)
        self._worker.start()

    def respond(self, text: str) -> None:
        self.cancel()
        self.wait()
        self._player.started.clear()
        if self.unanswered:
            text, self.unanswered = f"{self.unanswered} {text}", None
        self.marks = {"start": time.perf_counter()}
        if self._shared:
            self.history = self._shared.load()
        self._prepare(text)
        answer, self._turn = None, dialog.Turn()
        if self.awaiting:  # anything but a plain yes leaves things as they are
            if is_yes(text):
                answer = self._confirmed(self._pending, *self._rest)
            elif is_no(text):
                answer = lambda chunks, actions, generation: chunks.put("Okay, I left it.")
        self._pending = None
        intercept = getattr(self._toolbox, "intercept", None)
        if answer is None and self._state:
            self._turn = turn = dialog.read(text, self._state, intercept or (lambda words: []),
                                             self._contacts)
            if turn.forget:
                self.history = []
            if turn.reply:
                answer = lambda chunks, actions, generation: chunks.put(turn.reply)
            elif turn.calls:
                # no words to check these against: the record says what they mean
                answer = lambda chunks, actions, generation: self._steps(
                    turn.calls, None, actions, generation, chunks)
        if answer is None and intercept and (calls := two(text, intercept) or intercept(text)):
            answer = lambda chunks, actions, generation: self._steps(
                calls, text, actions, generation, chunks)
        self._worker = threading.Thread(target=self._run, args=(text, self._generation, answer),
                                        daemon=True)
        self._worker.start()

    def cancel(self) -> None:
        """Stop at once. Anything still being produced for this reply is stale."""
        self._generation += 1
        self._player.flush()

    def wait(self) -> None:
        if self._worker:
            self._worker.join()

    def _mark(self, name: str) -> None:
        self.marks.setdefault(name, time.perf_counter())

    def _produce(self, messages, generation, chunks: queue.Queue, errors: list,
                 actions: list) -> None:
        said = messages[-1]["content"]
        try:
            # a command is held back until it is clear that something will actually be done
            command = bool(self._toolbox and COMMAND.match(said))
            calls, text = self._model(messages, generation, None if command else chunks)
            if command and not calls and len(messages) > 2:  # did the old talk put it off?
                calls, text = self._model([messages[0], messages[-1]], generation, None)
            if command:
                for chunk in text:
                    chunks.put(chunk)
            doubtful = getattr(self._toolbox, "doubtful", None)
            # a question, or a remark, that gives no grounds for what the model wants to do
            talk = _QUESTION.match(said) or remark(said)
            if (self._words and doubtful and talk
                    and any(doubtful(call, said) for call in calls)):
                calls, _ = self._model(messages, generation, chunks, self._words)
                calls = []
            self._steps(calls, said, actions, generation, chunks)
            left = _PARTS.split(said)[len(calls):] if calls else []
            if left and not self._pending and all(result for _, result in actions):
                if not any("inside apps" in result for _, result in actions):
                    missed = " and ".join(part.strip(" .!?") for part in left)
                    self._put(f"I didn't do this part: {missed}.", chunks)
        except Exception as e:  # the server can fail in many ways; tell the user
            errors.append(e)
        finally:
            chunks.put(_DONE)

    def _model(self, messages, generation, chunks: queue.Queue | None,
               llm=None) -> tuple[list, list]:
        """One reply: its tool calls, and its text (also passed on at once if there is a queue)."""
        splitter, calls, text = ClauseSplitter(), [], []

        def out(found) -> None:
            for chunk in found:
                if not calls and CLAIM.search(chunk.replace("\u2019", "'")):
                    chunk = NOTHING_DONE
                text.append(chunk)
                if chunks:
                    chunks.put(chunk)

        for delta in (llm or self._llm)(messages):
            if generation != self._generation:
                break
            self._mark("first_token")
            if isinstance(delta, ToolCall):
                calls.append(delta)
            else:
                out(splitter.feed(delta))
        else:
            out(splitter.flush())
        return calls, text

    def _steps(self, calls: list, said: str, actions: list, generation: int,
               chunks: queue.Queue) -> None:
        """Run the calls in order, up to the first question or failure."""
        for i, call in enumerate(calls[:MAX_STEPS]):
            if generation != self._generation:
                return  # "stop" means the rest is not done
            result = self._toolbox.run(call, said)
            asked = isinstance(result, Confirm)
            if asked:
                self._pending, self._rest = result, (calls[i + 1:], said)
                self.pending_until = time.monotonic() + CONFIRM_S
                result = result.question
            actions.append((call, str(result)))
            self._put(result, chunks)
            if asked or not getattr(result, "ok", True):
                return

    def _confirmed(self, confirm: Confirm, rest: list, said: str):
        def answer(chunks, actions, generation) -> None:
            result = confirm.do()
            self._put(result, chunks)
            if getattr(result, "ok", True):
                self._steps(rest, said, actions, generation, chunks)
        return answer

    @staticmethod
    def _put(text: str, chunks: queue.Queue) -> None:
        splitter = ClauseSplitter()
        for chunk in [*splitter.feed(f"{text}\n"), *splitter.flush()]:
            chunks.put(chunk)

    def _answer(self, answer, chunks, errors, actions, generation) -> None:
        try:
            answer(chunks, actions, generation)
        except Exception as e:
            errors.append(e)
        finally:
            chunks.put(_DONE)

    def _run(self, text: str, generation: int, answer=None) -> None:
        local = datetime.now().astimezone()
        offset = local.strftime("%z")
        now = (f"{local:%A %d %B %Y, %H:%M}, local time on this laptop "
               f"({local.tzname()}, UTC{offset[:3]}:{offset[3:]})")
        rules = TOOLS if self._toolbox else NO_TOOLS
        messages = [{"role": "system", "content": f"{SYSTEM}{rules}\n\nCurrent date and time: {now}."},
                    *self.history, {"role": "user", "content": text}]
        chunks, errors, actions = queue.Queue(), [], []
        if answer:  # the reply to a yes or no needs no model
            threading.Thread(target=self._answer,
                             args=(answer, chunks, errors, actions, generation),
                             daemon=True).start()
        else:
            threading.Thread(target=self._produce,
                             args=(messages, generation, chunks, errors, actions),
                             daemon=True).start()
        while (chunk := chunks.get()) is not _DONE and generation == self._generation:
            self._say(chunk, generation)
        if errors:
            print(f"\n  language model error: {errors[0]}")
            self._say(FAILED, generation)
        still = self._state and self._state.task()  # it may just have been finished
        if self._turn.then and still and generation == self._generation:
            self._say(self._turn.then, generation)
        while not self._player.idle and generation == self._generation:
            time.sleep(0.02)
        heard = " ".join(t for t in self._player.started if t != FAILED)
        if self._pending:  # the time to say yes starts when the question has been said
            self.pending_until = time.monotonic() + CONFIRM_S
        self._note(text, actions, heard, errors)
        if self._turn.forget:
            actions, heard = [], ""
        private = any(self._private(call) for call, _ in actions)
        if self._state:
            for call, result in actions:
                self._record_action(call, result)
        if private:  # who and what about stays; the words of a message do not
            who = self._state.person() if self._state else None
            text = f"(a request about {who or 'someone'})"
            actions = [(ToolCall(c.name, {k: v for k, v in c.arguments.items() if k != "text"}), r)
                       for c, r in actions]
        if actions:  # it happened, whether or not the result was heard
            self.history.append({"role": "user", "content": text})
            made, results = [], []
            for i, (call, result) in enumerate(actions):
                call_id = f"call{len(self.history)}_{i}"
                made.append({"id": call_id, "type": "function", "function": {
                    "name": call.name, "arguments": json.dumps(call.arguments or {})}})
                results.append({"role": "tool", "tool_call_id": call_id, "content": result})
            # one message for them all, or the model learns to make one call at a time
            self.history += [{"role": "assistant", "content": "", "tool_calls": made}, *results]
        elif heard:  # keep only what was actually played
            self.history += [{"role": "user", "content": text},
                             {"role": "assistant", "content": heard}]
        elif generation != self._generation:
            self.unanswered = text
        asked = [i for i, m in enumerate(self.history) if m["role"] == "user"]
        if len(asked) > self._keep:
            del self.history[:asked[-self._keep]]
        if self._shared:
            self._shared.save(self.history)

    def _private(self, call) -> bool:
        private = getattr(self._toolbox, "private", None)
        return bool(private and private(call.name))

    def _record_action(self, call, result) -> None:
        ok = getattr(result, "ok", True)
        device = "phone" if "phone" in str(result) else "laptop"
        self._state.did(call.name, device, ok)
        if call.name != "unsupported":
            self._state.mention("last", {"tool": call.name, "args": call.arguments or {}})
        if call.name == "open" and ok:
            self._state.using(str(call.arguments.get("name", "")).lower(), device)
        elif call.name in ("search_maps", "maps_route", "add_stop") and ok:
            self._state.using("maps", device)
        elif call.name == "search_youtube" and ok:
            self._state.using("youtube", device)
        elif call.name in ("play_music", "search_spotify"):
            self._state.using("spotify", device)
        elif call.name == "message":
            self._state.using("whatsapp", "phone")

    def _note(self, said: str, actions: list, reply: str, errors: list) -> None:
        if not self._record:
            return
        calls = [{"tool": c.name, "arguments": c.arguments, "result": str(r)} for c, r in actions]
        context = {}
        if self._turn.used:
            context["used"] = self._turn.used
        if self._state and (task := self._state.task()):
            context["missing"] = task["missing"]
        private = any(self._private(c) for c, _ in actions) or (
            self._turn.used or _PERSONAL.search(said))
        if private:  # enough to find a bug: which action, what was given, whether it worked
            calls = [{"tool": c.name, "given": sorted(c.arguments or {}),
                      "ok": getattr(r, "ok", True)} for c, r in actions]
            said = reply = PRIVATE
        turn = {"said": said, "reply": reply,
                "seconds": round(time.perf_counter() - self.marks["start"], 2), "calls": calls}
        if context:
            turn["context"] = context
        if errors:
            turn["error"] = str(errors[0])
        try:
            self._record(turn)
        except OSError as e:
            print(f"\n  could not write the conversation log: {e}")

    def _say(self, chunk: str, generation: int) -> None:
        try:
            samples, _ = self._tts(chunk)
        except Exception as e:
            print(f"\n  speech output error: {e}")
            return
        if generation != self._generation:
            return
        self._mark("first_audio")
        self._player.play(samples, chunk)
        self._on_chunk(chunk)
