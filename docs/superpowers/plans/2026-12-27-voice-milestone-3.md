# Adam voice, milestone 3 (streaming LLM into speech) Implementation Plan

**Spec:** `docs/design.md`. Native execution, TDD.

**Goal:** `python -m adam_voice` hears you, and starts speaking the reply phrase
by phrase while the LLM is still generating.

**Constraints:** short first chunk (at most about 30 characters). Half-duplex:
the mic is ignored while Adam speaks (barge-in is milestone 4). History keeps
only text that started playing. Adam must not claim it did an action: tools do
not exist yet. Nothing said is written to disk.

**Review focus:** decimals and abbreviations split mid-phrase; markdown or emoji
read aloud; LLM server failing mid-conversation; Adam answering its own voice;
a cancelled reply still producing audio.

- [x] `turns.py`: ask the turn model again after 1 s of silence.
- [x] `splitter.py`: `ClauseSplitter.feed(delta) -> list[str]`, `.flush()`.
- [x] `speaker.py`: `Player.play(samples, text)`, `.fill(out)`, `.flush()`, `.idle`, `.started`.
- [x] `responder.py`: `Responder(llm_stream, synthesize, player).respond(text)`, `.busy`, `.cancel()`, `.history`.
- [x] `__main__.py` (`--text`, `--mute`), `start-adam.cmd`, measure.
