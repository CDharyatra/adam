# AGENTS.md — read this first

**This file is the entry point for anyone (human or AI agent) resuming work on
Adam.** It tells you where the project is and exactly what to do next.

- **Authoritative status log:** [`HANDOFF.md`](HANDOFF.md) — read it in full
  before doing anything. It records what is implemented, what is device-verified,
  and what still has to happen on a phone.
- **Original brief:** `ai_implementation_tasks.pdf`. **This file is gitignored,
  so it is NOT in the repo** — keep your own local copy if you have it. Where the
  brief and `HANDOFF.md` disagree about grading language, the brief wins.

---

## Hard rules (do not violate)

- Work **strictly task by task** in the brief's dependency order:
  `6 → 7 → 8 → 9 → 10 → 11 → 12 → 13 → 14 → 15`. Do **not** start a higher task
  until the current one is finished.
- **Device-verify on the real phone.** JVM tests alone are not proof.
- **Safety model:** calls, alarms, timers and calendar events execute directly
  when the details are clear; missing/unclear details must trigger a question.
  **Email is draft-only. WhatsApp is draft-only and the user presses Send**
  (the only authorised message recipient is **"Rohan"**). Spotify is open/search
  only.
- **Synthetic content only.** No real calls or messages except to "Rohan". No
  purchases, no destructive settings, no automatic UI submission.
- **Never fabricate** success, checksums, performance figures, or device/model/
  JNI claims. Model digests must come from an upstream-published checksum;
  otherwise record `Unverified` — never invent or self-certify.
- **Do not** bypass or embed gated-model tokens (Gemma). Keep MLC disabled, the
  ReasoningEngine a no-op, and no overlay.
- **Do not commit or push unless the user explicitly asks.**

---

## Where the project is (as of 2026-12-09)

- **Tasks 1–9:** done and device-verified on the test phone (see `HANDOFF.md` §0).
- **Task 10 — evaluate one mobile STT branch:** *engineering complete and run on
  the device*, but **ON HOLD** — the authoritative held-out WER/CER needs the user
  to record a corpus. Branch B (Moonshine Streaming) is a documented blocker
  (ONNX Runtime `libonnxruntime.so` soname clash) and is out of scope by decision.
  No authoritative STT numbers exist yet.
- **Tasks 11–15:** not started.

---

## Resume here — next actions

**Step 1 — the user records the held-out corpus.** 36 clips, **one phrase per
clip, in order** (`c01` … `c36`), per
[`docs/task10-record-script.md`](docs/task10-record-script.md). Lines 31–36 are
non-commands (abstention cases) and are required. The user then says
"recordings done" and where the recorder saved them.

**Step 2 — the agent finishes Task 10.**
1. Pull the recordings off the phone with `adb`.
2. Convert to canonical 16 kHz mono PCM-16 WAV with `ffmpeg`, naming them
   `c01.wav … c36.wav` in the recorded order.
3. Build `corpus.tsv` from
   [`docs/task10-corpus-template.tsv`](docs/task10-corpus-template.tsv) (same
   lines; only the audio filenames change).
4. Push `corpus.tsv` + the WAVs to
   `/sdcard/Android/data/com.adam.assistant/files/eval/` on the phone.
5. In the app: **Capture diagnostics → Provision eval models → Run evaluation**.
6. Record the authoritative WER/CER/intent/entity/abstention numbers in
   `HANDOFF.md` §"Task 10" **with device/OS/ABI/model revision**, then close
   Task 10 in the TL;DR table.

**Step 3 — start Task 11** (offline TTS / half-duplex audio). See `HANDOFF.md`.

If the user instead says to skip ahead, treat Task 10 as
"engineering-complete, evaluation-pending" and note it as an open item.

---

## Environment / build (Windows)

- Set `JAVA_HOME` to Android Studio's JBR, e.g.
  `C:\Program Files\Android\Android Studio\jbr`.
- Create `local.properties` with `sdk.dir=…` (it is gitignored and will be
  missing after a fresh clone).
- Build / test commands:
  - `.\gradlew.bat :app:testOnlineDebugUnitTest`
  - `.\gradlew.bat :app:lintOnlineDebug`
  - `.\gradlew.bat :app:assembleOnlineDebug`
  - `.\gradlew.bat :app:assembleOfflineDebug`
- **Current green baseline:** 294 tests / 0 failures; lint 0 errors; both debug
  APKs assemble. (The offline variant has no INTERNET permission by design.)

## Test device

- **<device-model>**, adb serial `<device-serial>`, Android 17 / SDK 37,
  `arm64-v8a`, uid `<app-uid>`. **Update the serial if your phone differs.**
- adb: `C:\Users\<you>\AppData\Local\Android\Sdk\platform-tools\adb.exe`
- Launch: component `com.adam.assistant/.ui.MainActivity`.
- `com.adam.assistant/.core.AssistantService` is **not exported** → start it by
  tapping **START ADAM** in the UI.
- Provisioned models live in `/sdcard/Android/data/com.adam.assistant/files/`
  (Vosk, Whisper small.en, Moonshine tiny, Zipformer 20M, Whisper tiny
  multilingual). The eval folder is `.../files/eval/`.
