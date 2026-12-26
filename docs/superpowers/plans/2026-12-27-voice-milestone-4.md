# Voice milestone 4: barge-in and echo cancellation

**Goal:** you can interrupt Adam by speaking; it does not interrupt itself.
**Spec:** docs/design.md ("Not hearing itself", pause-and-resume barge-in).

## Behaviour
- Mic audio goes through WebRTC AEC3, with the played audio as reference.
- While Adam speaks, ~250 ms of speech pauses it (100 ms when listening).
- A real word cancels the reply and the words carry on as your next turn.
- Noise, "mm"/"yeah"/"okay", or Adam's own words: it resumes.
- "stop" cancels without a new reply.
- The first 0.5 s of playback cannot be interrupted.
- History keeps only what was played. If you add to a question before Adam
  has said anything, both parts are answered together.
- `--no-barge` keeps the old half-duplex behaviour.

## Tasks (test first)
- [x] `echo.py`: EchoCanceller(reference 24 kHz in, clean(frame 16 kHz))
- [x] `speaker.py`: pause, resume, tap of what was played
- [x] `turns.py` / `listen.py`: stricter onset while barging; `Listener.active`
- [x] `conversation.py`: the barge-in loop
- [x] `responder.py`: join an unanswered question with its continuation
- [x] wire into `__main__.py`, dependency pins, synthetic echo test, commit
