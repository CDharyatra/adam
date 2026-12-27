# Voice milestone 6a: actions and notes

**Goal:** timers and reminders, notes, open apps and websites, volume and media.
WhatsApp and email drafts are 6b.
**Spec:** docs/design.md ("Tools").

## Behaviour
- The model picks a tool (llama.cpp tool calling). Arguments are checked
  against the schema; a bad call does nothing and Adam says so.
- The tool writes the spoken result itself, so Adam only claims what happened.
- Cancelling a timer or deleting a note asks first. The yes is bound to that
  one item, expires after 20 s, and is dropped by "stop" or anything else said.
- Apps and websites come from the `[apps]` list in config.toml only. No shell,
  no file deletion.
- Timers and notes are kept in `voice/data/adam.db` (not committed). Timers
  ring only while Adam is running; missed ones are read out at the next start.

## Tasks (test first)
- [x] `tools.py`: Tool, Confirm, Toolbox (schema check)
- [x] `store.py`, `actions.py`: the tools
- [x] `stages/llm.py`: tool calls from the stream
- [x] `responder.py`: run tools, confirmations, history
- [x] `conversation.py`: ring timers, accept "yes" to a question
- [x] wire into `__main__.py`, test with the real model, commit
