# AGENTS.md — read this first

At the start of every session read [`docs/PROGRESS.md`](docs/PROGRESS.md) and check Adam's logs
as it says. It holds the plan and what is left. (`HANDOFF.md` describes the old on-device app,
which was removed; it is history only.)

## Rules

- AI runs only on the owner's laptop. No Android accessibility service.
- Confirm before sending, calling, commenting, posting, deleting or buying. Never touch
  payments, banking, passwords or OTPs.
- Test messages and calls only to the contacts the owner has named for testing.
- Never claim success, figures or checksums that were not observed.
- Commit each part; do not push unless asked. The repository is public: no contact names, phone
  identifiers or log contents in committed files.

## Build and test

- Laptop (in `voice/`): `.venv\Scripts\python.exe -m pytest -q --deselect tests/test_llm.py`
- Phone (in `phone/`): `gradlew testDebugUnitTest lintDebug assembleDebug`, with `JAVA_HOME` and
  `GRADLE_USER_HOME` under `D:\AndroidDev`
- Phone server: `python -m adam_voice.link`. Laptop voice: `python -m adam_voice`
