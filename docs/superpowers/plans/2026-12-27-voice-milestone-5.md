# Voice milestone 5: wake word and talk key

**Goal:** Adam sleeps until you say "Hey Adam" or press a key.
**Spec:** docs/design.md (state machine: idle, listening, 8 s follow-up).

## Behaviour
- Asleep, audio goes only to the keyword spotter. Nothing is transcribed.
- On waking by voice, the last 1.5 s is replayed to the recogniser, so
  "Hey Adam, what time is it" works in one breath; the wake phrase is cut.
- A short beep says it is awake.
- 8 s with no speech, outside a reply, puts it back to sleep.
- Talk key: Ctrl+Alt+A from any window (Enter/Space in Adam's window). It
  wakes when asleep and cuts the reply while speaking.
- `--no-wake` keeps the old always-listening behaviour.

## Tasks (test first)
- [x] `stages/kws.py`: one KeywordSpotter for both keyword files
- [x] `conversation.py`: sleep, wake, replay, strip the phrase, follow-up window
- [x] `keys.py`: global talk key
- [x] wire into `__main__.py`, measure, commit
