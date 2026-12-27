# Agent slice 1: plug-in core, multi-step, log, apps, projects, Maps

**Spec:** docs/design.md. Laptop only.

## Behaviour
- One file per app in `adam_voice/capabilities/`, found automatically.
- A capability returns an Action (target, execute, verify, what to say). The
  core asks first when needed, runs it, checks it and words the result.
- "Done" wording only when a check saw it.
- Several actions in one command run in order; a failure stops the rest; a
  question pauses them and a yes continues.
- Every action goes to `voice/data/actions.jsonl`; `--log` prints it.
- Apps and project folders come from config.toml only.
- Maps: destination, stops (up to 9), "add a stop" edits the current route.

## Tasks (test first)
- [x] `tools.py`: Action, Status, verify-and-word, risk, log
- [x] `capabilities/`: timers, notes, desktop, projects, maps
- [x] `windows.py`, `actionlog.py`
- [x] `responder.py`: run several calls, pause and continue
- [x] run typed commands repeatedly with the real model; record success rate

## Result (2026-12-27)

- 131 tests pass.
- `python evals/run.py`, real model, machine faked: 75/75 runs (15 cases, 5
  each). Median 0.3 to 1.9 s to finish a typed command, without speech or
  waiting for windows.
- Real laptop, typed, muted, once each: Notepad, Calculator, VS Code and the
  Adam project opened and were seen; the Maps link with one stop was opened
  (not checked on screen). First audio 1.8 to 2.2 s after the request.
- Found and fixed: recording past actions one per message made the model drop
  the stop (2 of 5); one message per command keeps it (5 of 5).
- Not tried: by voice, media keys for real, more than nine stops in Maps.
