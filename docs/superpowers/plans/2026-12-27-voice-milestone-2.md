# Adam voice, milestone 2 (streaming STT, VAD, turn detection) Implementation Plan

**Spec:** `docs/design.md` (state machine, "Turn end"). Native execution, TDD.

**Goal:** `python -m adam_voice.listen` shows words while you talk and one final
transcript when you have finished.

**Constraints:** 16 kHz mono float32, 512-sample frames. The audio callback only
copies. VAD enter 0.5 / exit 0.35. Ask Smart Turn after 200 ms of silence;
"incomplete" waits up to 2 s. 320 ms pre-roll. Turn cap 30 s.

**Review focus:** clicks/noise bursts must not start a turn; a mid-sentence pause
must not end it; endless noise or monologue hits the cap; a missing or busy
microphone gives a plain message; frames dropped under load are counted and shown.

- [x] Task 1: `turns.py` — `TurnDetector(turn_probability, settings)`, `.feed(frame, speech_prob) -> Start(audio) | End(reason) | None`, reasons `complete|timeout|max`. Tests in `tests/test_turns.py`.
- [x] Task 2: `listen.py` — `Listener(vad, detector, stt).feed(frame) -> Partial(text) | Final(text, reason) | None`; empty transcripts dropped. Tests in `tests/test_listen.py` with fakes, plus a real-model run over a wav.
- [x] Task 3: `mic.py` + CLI (`--wav`, `--device`, `--devices`); check the microphone opens; measure turn delay and mid-sentence pauses on synthetic speech.
