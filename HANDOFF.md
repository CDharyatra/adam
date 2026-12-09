# Adam — Handoff and Device-Test Guide

State as of 2026-12-09. Companion to `ai_implementation_tasks.pdf`.
Read the PDF for the exact grading language; this file records what is
actually implemented, what is verified, and what must be done on a phone.

**Resuming on a different machine? Start with [`AGENTS.md`](AGENTS.md) — it is
the entry point and tells you exactly where to continue.**

---

## 0. TL;DR

| Task | Code/JVM state | What is left |
|---|---|---|
| 1 Build baseline | Done, verified | Release alignment/16 KB audit on a real release pipeline |
| 2 Coordinator + mock executor | Done, verified | — |
| 3 Typed input / PTT / readiness | Done, verified | Device UI/TalkBack/permission acceptance |
| 4 Deterministic routing | Done, verified | — |
| 5 Schemas / dialogs / consent | Done, verified | Adapter-side negative cases on device |
| 6 Bounded app adapters | Done, device-verified | — |
| 7 Cancellation / single-owner state | Done, device-verified | — |
| 8 Capture-only diagnostics / replay | Done, device-verified | — |
| 9 Hash-verified provisioning / offline | Done, device-verified | Cancel/skipped paths JVM-covered (see §3) |
| 10 One mobile STT branch | Engineering done; eval harness device-run | Authoritative held-out WER blocked on user recordings; Branch B blocked (ORT soname clash) |
| 11 Offline TTS / half-duplex | **Not started** | Entire task is audio/device-bound |
| 12 Lifecycle / resource limits | **Not started** | Entire task is device/API-bound |
| 13 Optional LLM proposal-only | Implemented (default OFF), JVM-tested | LiteRT-LM pin/migration, MediaPipe hardening, held-out evaluation |
| 14 Stage-separated tests / gates | **Not started** | Test assets + measured phone metrics |
| 15 VAD / wake | **Not started** | Only after 14 passes |

Work in the brief's dependency order: **6 → 7 → 8 → 9 → 10 → 11 → 12 → 13 → 14 → 15**.
Task 9's real-artifact work can run alongside 8, but do not skip 7/8.

Current verified state on the original machine:

- `:app:testOnlineDebugUnitTest` — **294 tests, 0 failures**
- `:app:lintOnlineDebug` — **0 errors / 0 fatal** (59 style warnings)
- `:app:assembleOnlineDebug` and `:app:assembleOfflineDebug` — both assemble
- Offline merged manifest has **no INTERNET / ACCESS_NETWORK_STATE**; online keeps them
- APKs: `app/build/outputs/apk/{online,offline}/{debug,release}/`

These are JVM/build results. They are **not** proof of Android device behavior.

---

## 1. What is already implemented

### Task 1 — reproducible build baseline
- AGP 8.5.1, Gradle 8.7, Kotlin 1.9.22, compile/target SDK 34, minSdk 26,
  NDK 25.1.8937393, Java/JVM target 11, CMake 3.22.1.
- MLC native scaffolding isolated and disabled; no MLC enablement.
- `local.properties` is intentionally gitignored.

### Task 2 — shared coordinator and mock executor
- `core/AssistantCoordinator.kt` owns parse → validate → dialog → consent →
  execute, independent of mic/TTS/download singletons.
- `submitText(text, source, mode)` is the single seam for typed and recognized
  text. Modes: `PARSE_ONLY`, `DRY_RUN`, `EXECUTE`.
- Typed `CandidatePlan` → `ValidatedPlan`; JSON exists only at model boundaries.
- `executor/ActionPort.kt` + `MockActionPort.kt` record operations without
  intents/clicks/messages; outcomes distinguish DraftOpened, SearchOpened,
  LaunchRequested, ObservedComplete, Failed, TimedOut, Cancelled, Unknown.
- Pure tests cover Spotify open, arithmetic, message draft, yes/no follow-ups,
  and malformed/timeout LLM output failing closed.

### Task 3 — typed input, visible PTT, capability readiness
- MainActivity exposes typed Parse/Preview/Execute, hold-to-talk and
  tap-start/tap-stop, transcript editing, Cancel current command, Stop speaking,
  Stop Adam; large labeled controls.
- Separate capability readiness from service existence; typed preview works with
  no models and denied permissions.
- New installs default to foreground PTT with LLM/wake OFF; existing choices
  migrate.
- Visible approval panel (`approvalPanel`, `btnApprove`, `btnReject`) exists.

### Task 4 — deterministic routing and payload preservation
- Immutable raw text is preserved; arguments extracted case-insensitively
  without lowercasing/rewriting names, bodies, or URLs.
- Specific settings/notifications/camera forms match before generic open;
  `open up` handled; `unmute` distinguished; negated/unsupported compounds
  abstain instead of matching a substring.
- Typed stage candidates; malformed/invalid model candidates abstain; vague
  music asks for clarification; template cutoff bounded; sensitive executable
  learning disabled; templates deletable.

### Task 5 — schemas, dialogs, immutable consent
- `llm/StrictJson.kt`: strict single-value JSON (rejects duplicate keys,
  prose, fences, trailing junk, wrong types, multiple objects).
- Action-specific schemas + allowlisted capability registry.
- Recipient-first flow: validate → resolve recipient → fill slots → exact
  preview → consent. Stable contact/phone IDs, multiple numbers, same-name
  ambiguity, Unicode-aware matching, explicit region for international numbers.
- Consent binds plan revision, app, operation, recipient variant, exact body,
  and expiry. Edits/mode change/error/cancel/stop invalidate it. `"yes but
  don't send"` is not assent. Executor cannot run without `ValidatedPlan` and
  consent.
- Model cannot invent package/phone/contact IDs (`reservedParamKeys`), and
  generic CLICK/TYPE/LONG_CLICK are not exposed to the LLM.
- Visible final approval control wired.

### Task 6 — bounded app adapters and no false success
- `core/LaunchableApps.kt`: user-facing registry with aliases, OEM names,
  `Found/Ambiguous/NotFound`, package resolution. `KnownApps` delegates to it.
- Gmail fixed to `com.google.android.gm`.
- Package-scoped WhatsApp/Spotify intents, missing-handler/`SecurityException`
  handling, deliberate fallbacks.
- `QUERY_ALL_PACKAGES` removed; scoped `<queries>` for MAIN/LAUNCHER, web,
  DIAL, mailto, geo, spotify, SET_ALARM, SET_TIMER, calendar INSERT,
  IMAGE_CAPTURE, TTS_SERVICE, and known packages.
- Spotify = open/search only; never auto-playback.
- WhatsApp = canonical-number prefilled draft; no auto-Send path.
- Calls use `ACTION_CALL` gated on `CALL_PHONE` (one-time platform grant), not
  `ACTION_DIAL`; calls/alarms/timers complete directly with no per-action Adam
  confirmation. `SEND_MESSAGE`/`SEND_EMAIL` stay draft-only.
- Email/`mailto:` built as a single `Uri.parse("mailto:...?subject=...&body=...")`
  so the address is never dropped; `email <addr> about <subject>` sets subject.
- Alarm/timer declare the real constant `com.android.alarm.permission.SET_ALARM`
  (the `android.permission.SET_ALARM` alias is undefined and made the clock app
  reject the intents) and dispatch with `EXTRA_SKIP_UI`.
- Calendar parses natural-language date/time (`core/DateTimeParser.kt`:
  today/tomorrow/`in N days`/weekday/`Mon D`/ISO/`MM/DD`, `H pm`, `24:00`,
  `for N minutes`) into a required `start`; a missing/ambiguous time asks
  instead of inventing one. Writes via `CalendarContract` after `WRITE_CALENDAR`;
  no invented start date.
- Contact resolution is suggestion-only: any fuzzy hit becomes
  `ContactMatch.Ambiguous` and Adam asks "Did you mean X?"; the user must confirm
  before any action.
- Accessibility service uses `ScreenQuery` with `ScreenItem` guards:
  nonblank, unique, visible, enabled, actionable; focused-only typing; no
  arbitrary editable-field fallback; ancestor clickable handling.
- Honest result strings; no "sent/delivered/playing/created" without evidence.
- WhatsApp deep links cannot confirm a chat actually opened, so the result
  speech is conditional: "I opened WhatsApp for X. If a chat opened, your draft
  is prefilled; nothing is sent until you press send yourself." SMS keeps the
  direct "with a draft for X" wording (its compose screen is prefill-verified).
- Contact loading is not truncated below a real address book: the old
  `Contacts.load(max = 200)` silently dropped every contact past the first 200
  alphabetically (a 568-contact book pushed "Rohan" out). The cap is now a
  5,000-entry memory guard, not a working limit.

### Task 9 — explicit, hash-verified, independently offline provisioning
- `core/ProvisionSafety.kt`: archive containment via real descendants; rejects
  blank/absolute/traversal/symlink/special entries.
- `core/ProvisionBudget.kt`: download/extraction free-space gates in every
  `ensure*` path.
- `core/ProvisionHashes.kt`, `core/ProvisionVerifier.kt`,
  `llm/ModelRegistry.kt`: streaming SHA-256, typed artifact checks
  (`Ok/Missing/TooSmall/SizeMismatch/HashMismatch/Unverified`), versioned
  registry with runtime/arch/language/revision/license/artifacts.
- Verification wired into sherpa and LLM-task on-device size checks.
- Resumable downloads: Range resume via `.partial`, 416 → restart, premature
  EOF → fail (never promote a truncated file), atomic rename.
- Atomic staging + activation for speech zip and KWS tar models; a failed
  update leaves the previous good profile intact.
- Strict `offline` product flavor: INTERNET and ACCESS_NETWORK_STATE removed
  from the **merged** manifest via `tools:node="remove"`; `OFFLINE_BUILD`
  compile flag makes `hasNetwork()` false. Merged-manifest check passed.
- `core/CancelSignal.kt` + `core/HttpDownloadContract.kt`: one token per job
  (no shared flag); Range/Content-Range/identity planning, 416 → restart,
  premature EOF → fail.
- `llm/ModelPromotion.kt` + `llm/NativeModelSmoke.kt`: hash/size verify → real
  native load → atomic activation; `Skipped` is logged, never claimed as pass.
- `llm/ModelImport.kt` + SAF `OpenDocument`/`OpenMultipleDocuments`: explicit
  format chooser, content-URI copy into app-private storage, archive
  extraction, verify+smoke, atomic activate; no all-files permission.
- Real registry data: revisions/licenses/exact bytes; upstream LFS SHA-256 for
  the sherpa encoder/decoder and the Gemma task; Vosk/KWS stay exact-byte.

**Task 9 — closed.** See §3 for the 2026-11-30 device evidence.

### Task 13 — optional LLM is genuinely optional and proposal-only
- Default OFF (`Preferences.isLlmEnabled` default `false`), ON_DEMAND/warm are
  separate; deterministic readiness never waits for the LLM.
- Strict single-object schema rejects unknown/duplicate keys, trailing prose,
  fences, multiple objects, wrong types; multiple-object rejection is tested.
- Reserved params (`package`, `phone`, `contact_id`, `phone_id`) are stripped;
  model proposals still pass full policy and consent.
- MediaPipe remains real but maintenance-only; MLC stays disabled;
  ReasoningEngine no-op.

**Still missing in code:** LiteRT-LM 0.19.0 pinning/migration and compatibility
verification, MediaPipe serialized-generation/cancellation/release hardening,
output/context bounds, and the held-out evaluation.

---

## 2. New machine setup

### 2.1 Repo + toolchain

```powershell
git clone <your-repo-url>
cd "project adam"   # or whatever the clone folder is named
```

Install Android Studio (for its JBR + SDK manager), SDK Platform 34,
Build-Tools 34.x, NDK **25.1.8937393**, CMake **3.22.1**.

Create `local.properties` (it is gitignored; the original one is not in git):

```properties
sdk.dir=C:/Users/<you>/AppData/Local/Android/Sdk
```

Windows build shell:

```powershell
$env:JAVA_HOME='C:\Program Files\Android\Android Studio\jbr'
.\gradlew.bat :app:testOnlineDebugUnitTest :app:lintOnlineDebug :app:lintOfflineDebug :app:assembleDebug :app:assembleRelease --no-daemon --console=plain
```

macOS/Linux: set `JAVA_HOME` to Android Studio's `jbr` directory and use
`./gradlew` with the same task list.

**Do not use `:app:testDebugUnitTest` or `:app:lintDebug`** — adding product
flavors made them ambiguous. Use the flavor-qualified names above. `assembleDebug`
and `assembleRelease` still build all flavors.

### 2.2 Install on the phone

Enable Developer Options → USB debugging; connect; authorize the RSA prompt.

```powershell
adb devices
adb install -r app\build\outputs\apk\online\debug\app-online-debug.apk
adb shell am start -n com.adam.assistant/.ui.MainActivity
```

Online debug = provisioning/download tests. Offline debug =
`app\build\outputs\apk\offline\debug\app-offline-debug.apk` (no INTERNET).

Grant runtime permissions as needed:

```powershell
adb shell pm grant com.adam.assistant android.permission.RECORD_AUDIO
adb shell pm grant com.adam.assistant android.permission.READ_CONTACTS
adb shell pm grant com.adam.assistant android.permission.POST_NOTIFICATIONS
```

`POST_NOTIFICATIONS` exists only on API 33+; a failure on older Android is fine.

Enable accessibility manually: Settings → Accessibility → Adam. (ADB enabling
is possible but version-finicky; prefer the UI.) The component is
`com.adam.assistant/com.adam.assistant.accessibility.AdamAccessibilityService`.

Clean-state tests:

```powershell
adb uninstall com.adam.assistant   # also deletes app-private models
```

### 2.3 Evidence loop

Keep an `evidence/` folder outside git or add it to `.gitignore`.

```powershell
adb logcat -c
adb logcat -v threadtime > evidence\taskX-logcat.txt
adb shell screenrecord --time-limit 180 /sdcard/adam-taskX.mp4
adb pull /sdcard/adam-taskX.mp4 evidence\
adb shell dumpsys activity services com.adam.assistant
adb shell dumpsys meminfo com.adam.assistant
adb shell dumpsys thermalservice
adb shell dumpsys batterystats com.adam.assistant
```

Airplane mode (API 30+):

```powershell
adb shell cmd connectivity airplane-mode enable
adb shell cmd connectivity airplane-mode disable
```

---

## 3. Device task playbooks

### Task 6 — real-device adapter acceptance

**Goal:** prove the app hands off to launch/search/draft/dialer/compose screens
and never claims more than it observed.

**Before the phone work:** finish the JVM mock sequences if any are missing:
unavailable service/app, wrong window/package, duplicate/blank label, clickable
ancestor, stale node, type failure, canceled gesture, timeout, background-launch
denial. Use `ScreenItem` fixtures and assert `ScreenPick.Ambiguous/None` or an
aborted action. Also surface `LaunchableApps.Ambiguous` to the user as a
question rather than picking a winner.

**On the phone (synthetic content only):**
1. “Open <uninstalled app>” → honest not-installed/fallback, no fake launch.
2. “Open Spotify” → Spotify home. “Search <query> on Spotify”/play-on-Spotify →
   search screen, **no playback**.
3. “Message Adam Test saying hello” → approve → WhatsApp draft opens with the
   number/body prefilled. **Do not press Send.** Adam must say draft opened,
   not sent.
4. “Call Adam Test” → dialer prefilled, no auto-call.
5. “Email Adam Test about …” → compose draft; “text …” → SMS compose draft.
6. “Set alarm for 07:30” → clock alarm screen prefilled, result says confirm to
   save. “Set a timer for 5 minutes” → timer screen prefilled, confirm to start.
   “Add calendar event …” → calendar draft, or asks for a missing date.
7. With accessibility off, accessibility-dependent actions fail clearly (no
   hang). With it on, switch apps mid-action and confirm wrong-package abort;
   change the screen and confirm stale-node abort.
8. Check API 30+ package visibility: launchable apps resolve; unavailable ones
   do not silently pretend.

**Pass:** no sent/delivered/playing/created claim without evidence; no
auto-Send; no arbitrary editable-field fallback; no QUERY_ALL_PACKAGES.

**Verified on device** (<device-model>, Android 17/SDK 37, arm64-v8a,
`<device-serial>`, online debug APK):

| Command | Observed |
|---|---|
| `message Sarthak saying Hi there` | asks "Which contact did you mean: 08 Star Talk or Akshat?" |
| `Akshatt` | "I couldn't find Akshatt. Did you mean Akshat?" |
| `yes` | single number, WhatsApp draft confirm (nothing sent) |
| `text Akshat saying ...` then `no` | draft confirm, then "Okay, cancelled." |
| `call +19414110872` (preview) | `MAKE_CALL`, direct — no confirm dialog |
| `set a timer for 1 minute` | `SET_TIMER` dispatched, `OutcomeUnknown: Timer request sent for 1m 0s.` |
| `set an alarm for 6:45 am` | `SET_ALARM` dispatched; 06:45 alarm really created in Samsung Clock (then switched off) |
| `email adam.draft@example.com about Weekly update` | Gmail draft: To/Subject/Body correct |
| `add a calendar event Lunch tomorrow at 1pm` (preview) | `start=1795591800000` (Nov 25 13:00 IST), valid |
| `add a calendar event Coffee` | asks "When should the event start? Tell me a date and time." |
| `add a calendar event Adam Test tomorrow at 1pm` (execute, `WRITE_CALENDAR` granted) | "Saved calendar event: Adam Test at Nov 25, 13:00."; row confirmed in `content://com.android.calendar/events`, then deleted |
| `read screen` (accessibility OFF, execute) | policy-rejected "adapter unavailable" — fail-closed, no hang |
| `read screen` (accessibility ON, execute) | returned the live window text; capability panel shows "Accessibility: enabled" |
| `type adamwincheck` (execute, accessibility ON → `yes`) | `Typed: adamwincheck` into the **active** window's focused editable field; no stale/foreign window touched |
| `message rohan saying adam draft test please ignore` (execute → `yes`) | WhatsApp opened **Rohan's conversation** (`com.whatsapp.Conversation`) with the compose field prefilled `adam draft test please ignore`; nothing sent |
| result speech after the Rohan draft | `Outcome: DraftOpened(WhatsApp)`; "I opened WhatsApp for Rohan. If a chat opened, your draft is prefilled; nothing is sent until you press send yourself." |
| `text +15550001234 saying …` (execute) | WhatsApp opened to its **home** screen (synthetic number not registered → no chat compose); nothing sent |

Timers/alarms return `OutcomeUnknown` (dispatch confirmed, completion not
observed) — the timer is not claimed "created"; the alarm was independently
confirmed in the Clock app. The synthetic "Adam Test" event was deleted after
verification. `READ_CALENDAR`/`WRITE_CALENDAR` are granted on this phone.

**Task 6 — closed.** The two previously-open items are resolved (details in §1 and the device table above); no open items remain.
- WhatsApp draft-compose is device-verified end-to-end to a **registered**
  number (contact "Rohan", a designated test recipient): the chat opened with the
  body prefilled and nothing was sent. The result string is the softened one
  above, so it no longer implies a draft exists when the deep link cannot
  confirm a chat (the `+1555...` row stays honest under it).
- Enabled-accessibility wrong-window / stale-node: verified on device that the
  adapter acts on the **active** window only (`read screen` returns the live
  window; `type` writes only to the active window's focused editable field). It
  re-snapshots `rootInActiveWindow` for every action, so it never acts on a
  cached window; a missing/duplicate label aborts (`ScreenPick.None` /
  `ScreenPick.Ambiguous`), and typing requires a focused editable field (no
  arbitrary fallback). The exact "switch apps at the instant of execution" race
  cannot be scripted reliably through ADB; the design makes its worst case an
  abort, not an action on a guessed target.

**Evidence:** screen recordings, logcat, a short table of command → observed
screen → reported result.

---

### Task 7 — cancellation and single-owner state

**Goal:** Stop/Cancel invalidates authorization immediately, stops capture/TTS,
prevents further adapter steps, and rejects late callbacks; one recorder/one
native operation per owner.

1. Add temporary structured log markers for state transitions and generation
   IDs if they are inadequate (remove or keep behind debug).
2. Rapid Start/Stop (20×), then Stop during: download/provision, capture,
   decode, planning, TTS, adapter action. Repeat one-shot starts.
3. Revoke `RECORD_AUDIO` mid-capture, then re-grant.
4. Switch STT backend mid-session; background the app; rotate; screen off/on.
5. Kill the process (`adb shell am force-stop com.adam.assistant`) during work,
   relaunch; confirm STOPPED, no replay of old actions.
6. Trigger a late final/partial after Stop; confirm generation-ID rejection.
7. Measure cancellation-to-quiescence separately from immediate side-effect
   invalidation. A coroutine deadline is **not** proof native decoding stopped;
   if interruption is unsafe, show Canceling and discard the eventual result —
   never free a live recognizer or invent a stop JNI call.
8. Confirm pending dialogs/consent are cleared and no post-Stop audio plays.

**Pass:** exactly one recorder and one native operation per owner; no stale
action after Stop; no unexpected playback; one-shot returns to ready exactly
once; concurrent/repeated Start is single-flight.

**Evidence:** timestamped logcat, screen recording, cancellation-timing table,
`dumpsys activity services` before/after.

**Verified on device** (<device-model>, Android 17/SDK 37, arm64-v8a,
`<device-serial>`, online debug APK; structured `Adam` log markers plus `dumpsys
activity services`):

| Scenario | Observed | Evidence |
|---|---|---|
| Rapid Start/Stop ×20 | 20 `IDLE -> INITIALISING`, 20 `STOP requested`, 20 `GEN explicit-cancel`, 0 `START ignored`, no overlapping init, service gone afterwards | `t7_rapid_logcat.txt`, `t7_rapid_services.txt` |
| Stop during LISTENING | `STOP requested` → `LISTENING -> IDLE` in **2 ms**; recorder released 145 ms later; nothing processed; service stopped | `t7_stop_capture.txt` |
| Cancel during LISTENING | `CANCEL requested (state=LISTENING)` → `LISTENING -> IDLE` in **21 ms**; recorder released 110 ms later; **no `Heard`, no `GEN submit`** after cancel | `t7_cancel_listening.txt` |
| Stop during DECODE | `STOP requested` 318 ms after `REC close` → `LISTENING -> IDLE` in **1 ms**; **0 `Heard`, 0 `GEN submit`** afterwards (the eventual final was discarded) | `t7_stop_decode.txt` |
| Cancel during TTS/SPEAKING | `CANCEL requested (state=SPEAKING)` → `SPEAKING -> IDLE` in **79 ms** | `t7_capture_logcat.txt` |
| Cancel from IDLE | clean no-op (`GEN explicit-cancel`, state already IDLE, 1 ms) | `t7_cancel_speaking.txt` |
| Stop during SPEAKING silences TTS | `TTS start` → `STOP requested` → `TTS stop interrupted=true` in **3 ms**, `SPEAKING -> IDLE`; no `TTS done` afterwards | `t7_tts_stop.txt` |
| New Listen during SPEAKING silences TTS | `TTS start` → second Listen tap → `TTS stop interrupted=true` in **164 ms**, `SPEAKING -> LISTENING` | `t7_tts_supersede2.txt` |
| Recorder balance | every `REC open` paired with exactly one `REC close`; live count never exceeded 1; no `REC open` after Stop | all `t7_*` `REC ` lines |
| Revoke `RECORD_AUDIO` mid-capture | system kills the app on revoke (`ActivityManager: Killing … permissions revoked`); re-grant + relaunch → clean IDLE app | `t7_revoke_logcat.txt` |
| `am force-stop` mid-capture → relaunch | process killed with the recorder open; relaunch shows `START ADAM` / `Status: IDLE`, 0 service records, **no replayed action** | `t7_kill_logcat.txt` |
| One-shot returns to ready | normal voice one-shot, backgrounded, rotated, and screen-off captures each reach `SPEAKING -> IDLE` on their own | `t7_life_A/B/C/D.txt` |
| Pending consent cleared | typed cancel of a WhatsApp draft confirm removed the panel; a later `yes` became a fresh `NOVEL` reply (nothing executed) | `t7_cancel_logcat.txt` |

**Defects found and fixed during Task 7.**
- The voice one-shot path cancelled the very coroutine that was collecting STT
  results on the first final, so its `finally` saw `isActive == false` and the
  service stayed in `SPEAKING` until the next tap — a one-shot never returned to
  ready on its own. `startOneShotListening` now takes exactly one final via
  `firstOrNull()` and waits for the reply so the restore-to-ready block always
  runs.
- A full Stop left the reply **audible**: `cancelAllJobs()` did not call
  `tts.stop()`, and cancelling `speak()`'s coroutine only cancelled the
  continuation, so the native utterance kept playing to the end. `speak()` now
  calls `tts.stop()` on cancellation (`invokeOnCancellation`) and rethrows
  `CancellationException` instead of logging it as an error, and `stop()` also
  calls `tts.stop()` explicitly. `TtsEngine` logs `TTS start/done/stop` so
  playback is observable.

Both confirmed on device (the lifecycle and TTS rows above), by the JVM suite
(`:app:testOnlineDebugUnitTest`, 193 tests, 0 failures), and by lint
(`:app:lintOnlineDebug`).

Notes: the deterministic pipeline processes a command in a few milliseconds, so
the `GEN late-result-rejected` marker (superseding a slow in-flight submission)
is not reachable on device with the LLM off; that supersede path is covered by
the JVM tests `supersededSubmissionIsCancelledAndNeverExecutes` and
`cancelDuringRoutingPreventsExecution`, while the device-equivalent guarantee (a
late final after Stop/Cancel never reaches the parser) is shown by the
"no `Heard`/`GEN submit` after Stop/Cancel" rows. There is no user-facing STT
backend switch (Task 10 owns branch selection); the engine is chosen per capture
(`sherpa.isReady ? accurate : vosk`) and `audioOwner` serialises captures. The
screen-off capture is logcat-only evidence and re-engages the phone's secure
keyguard.

**Task 7 — closed.** No open items remain.

---

### Task 8 — capture-only diagnostics and canonical audio replay

**Goal:** one app-owned capture path, exact PCM saved only with consent, and
replay that can never execute anything.

1. First capture with wake/TTS/cues disabled; opt in; record a short command, a
   long dictation, and genuine silence; use manual end.
2. Verify the WAV is 16 kHz mono PCM16, includes first and last syllables, and
   plays at correct speed. Confirm the saved data never uploads and can be
   deleted.
3. Replay local audio: no microphone, wake, TTS, parser, or real executor.
   Show raw recognition separately from normalized policy and mock plan.
4. Fixtures: zero, minimum negative, maximum positive, known tone, short reads,
   stereo/downmix/resample, empty/corrupt files, EOF, repeated decode. Decode
   deterministically; Vosk accumulates finals and flushes EOF without
   duplication.
5. Distinguish capture/no-speech timeout, endpoint silence, hard cap, and
   manual end — genuine silence must not become a 15-second command decode.
6. Compare `MIC` vs `VOICE_RECOGNITION`; `UNPROCESSED` is optional measurement.
7. Confirm normal logs contain IDs/durations/versions/read/error/route/thermal
   categories only — no audio, transcript, contacts, bodies, screen trees, or
   app inventory.

**Pass:** replay cannot send/launch; WAV is correct; route/silencing diagnostics
separate capture failure from ASR error; retention/deletion works.

**Evidence:** WAV samples, replay logs, fixture results, log-redaction check.

**Verified on device** (<device-model>, Android 17/SDK 37, arm64-v8a,
`<device-serial>`, online debug APK; structured `Adam` log markers plus
`run-as com.adam.assistant`). All speech is synthetic: the known phrase
("open calculator") is host-side Windows SAPI output, played over the speaker
for the loopback row; no real person spoke and nothing was sent or launched.

Capture — one app-owned path (shares `AudioOwner` with live STT; 16 kHz mono
PCM16; same endpointing constants), wake/TTS/cues off (blocked unless the
service is `IDLE`):

| Scenario | Observed | Evidence |
|---|---|---|
| Short command (MIC) | `CAP close ... end=ENDPOINT_SILENCE samples=53248`; saved 106540-byte WAV | `t8_capture.txt` / `t8_capture2.txt` |
| Pulled big-file header | `RIFF/WAVE`, PCM fmt=1, **channels=1 rate=16000 byteRate=32000 blockAlign=2 bits=16**, `data` 106496 B → 53248 samples = **3328 ms**; device md5 **==** local md5 (`d0b30c11…`) | `raw_short_command_*.wav` |
| Genuine silence (MIC) | `end=ENDPOINT_SILENCE dur=3200ms` — **not** a 15 s decode | `t8_capture2.txt` |
| Genuine silence (VOICE_RECOGNITION) | `source=VOICE_RECOGNITION end=ENDPOINT_SILENCE dur=2176ms` | `t8_capture.txt` |
| Long dictation (MIC) | `kind=LONG_DICTATION end=ENDPOINT_SILENCE` (quiet room) | `t8_long.txt` |
| Manual end | `CAP open` → `CAP close ... end=MANUAL_END dur=2944ms`; button flips **END → START MANUAL**, `manualActive` reset | `t8_manual.txt` |
| Consent-gated save | clip written **only** when the box is ticked (`Saved short_command_…wav (172076 bytes)`); with it off, capture completes and nothing is written | `t8_capture2.txt`, `t8_loopback.txt` |
| Retention / deletion | `Deleted 2 clip(s)` → `No clips saved.` → `run-as ls files/diagnostics` = `total 0` | `t8_redact_delete.txt` |
| No upload | diagnostics package has no `http`/socket/`INTERNET` reference; clips live under `filesDir/diagnostics` (removed on uninstall) | source grep |

WAV correctness — first/last syllables + speed (item 2). Closed the loop with
the app's own raw-PCM `Play` (AudioTrack at the clip's own rate; **not** TTS and
separate from replay):

| Check | Observed | Evidence |
|---|---|---|
| Playback speed (known clip on host) | `PLAY rate=22050 ch=1 frames=42429 expectedMs=1924 wallMs=1968` → wall time ≈ the audio's own duration (≈2 %) | `t8_loopback.txt` |
| Speaker→mic loopback | start mic capture, then `Play` the phrase → `end=ENDPOINT_SILENCE dur=5376ms samples=86016 peak=32768 rms=2753 speech=true` | `t8_loopback.txt` |
| Captured clip re-recognised | Replay of the **captured** clip → Raw `open calculator` (both first and last words present, i.e. not truncated) | `t8_loopback.txt` |
| Captured clip header + span | ch=1 rate=16000 bits=16 samples=86016 dur=5376 ms; device md5 **==** local (`e78cccfe…`); speech blocks span 3020–4000 ms with 1360 ms trailing silence | `loop_short_command_*.wav` |
| Resample path | already-installed 22.05 kHz clip → canonicalised to 16 kHz → recognised exactly | `t8_capture3.txt` |

Replay safety (item 3): replay reads the file only — **0** `REC `/`TTS ` lines
around `REPLAY`; it uses the deterministic router + `MockActionPort`, never the
live/LLM parse pipeline and never the real executor; confirmation-gated actions
are not even mock-executed. The screen shows **Raw recognition**, **Normalized
policy**, **Decision**, **Mock plan**, **Mock result**, **Executed: false**
separately; `ReplayAnalysis.Report.summary()` is the length-only, log-safe
projection (`REPLAY raw=<15 chars> action=OPEN_APP decision=Valid hasPlan=true
executed=false`).

Route/silencing (items 5, 6): `MIC` and `VOICE_RECOGNITION` both captured; the
stop reasons are explicit (`MANUAL_END`, `ENDPOINT_SILENCE`, `NO_SPEECH_TIMEOUT`,
`HARD_CAP`, `TOO_SHORT`, `PERMISSION_DENIED`, `DEVICE_ERROR`) so a capture
failure is distinguishable from an ASR error (replay reports `unreadable WAV` /
`no installed speech model` separately). `UNPROCESSED` (optional) was not
measured.

Log redaction (item 7): normal logs carry IDs/durations/lengths only — `Heard
(whisper): <13 chars>`, `Heard one-shot input (13 chars)`, `REPLAY raw=<15
chars>`, `CAP result kind=… dur=…ms samples=…`; a grep of every Task 8 log for
spoken words / contacts / bodies found **no** transcripts.

Fixtures (item 4) are JVM-only: `WavIoTest` 11 (zero, `Short.MIN_VALUE`,
`Short.MAX_VALUE`, known-tone byte-exact round trip, short reads, stereo /
downmix / resample, empty / corrupt / truncated, EOF), `ReplayDecoderTest` 7
(final accumulation + EOF flush without duplication, repeated decode identical),
`EndpointDeciderTest` 7, `ReplayAnalysisTest` 7, `DiagnosticsStoreTest` 3,
`SafeLogTest` 4 — full suite **`:app:testOnlineDebugUnitTest` 232 tests, 0
failures**, `:app:lintOnlineDebug` clean.

Notes: `NO_SPEECH_TIMEOUT`, `HARD_CAP` and `TOO_SHORT` are JVM-verified only —
the room's noise floor exceeds the 800 threshold so "genuine silence" stops via
`ENDPOINT_SILENCE`, and a <143 ms (`MIN_SAMPLES`) manual end is not reliably
scriptable through ADB. The `Play` affordance emits raw PCM at the clip's own
rate; it is not a TTS call and does not go through `ReplayRunner`.

**Task 8 — closed.** No open items remain.

---

### Task 9 — real-artifact and on-device provisioning acceptance

**First finish the code gaps:**
- SAF `OpenDocument` import via `ContentResolver`, copied into persistent
  app-private storage; never treat a content URI as a path; no all-files
  permission; canceled import leaves the old profile.
- Per-job download cancellation (not the shared flag).
- Range/Content-Range/identity validation, ignored ranges, 416, premature EOF
  for every download path.
- Native smoke test before replacing a good profile.
- Real `ModelRegistry` entries: exact filenames, bytes, immutable revision,
  license/NOTICE, tokenizer/template compatibility.

**Digests:** use checksums published by the upstream artifact source. If none
exist, record `Unverified` and say so. **Do not invent or self-certify
checksums.**

**On the phone:**
1. Cold/warm startup with verified models: zero Adam DNS/HTTP requests even
   with networking enabled; airplane mode also works. Use
   `dumpsys netstats detail` filtered to Adam's UID plus logs; the offline
   build is the strongest check because it has no INTERNET permission.
2. Install the offline APK, import via SAF, confirm no download path runs.
   Note: third-party apps may still need their own network for WhatsApp
   delivery or Spotify remote playback — that is not Adam's network.
3. Negative cases: wrong format/language/architecture, same-size corruption,
   interrupted download, 401/403, low space, canceled import, failed update.
   None may become Ready; the previous good profile must survive.
4. Verify full models before native creation; smoke test before activation.
5. Confirm provisioning is off the typed-command critical path.

**Pass:** strict flavor has no INTERNET in merged manifest/APK (already true);
no false Ready; no working-profile loss; no download on typed-command path.

**Evidence:** registry snippets + upstream digest source, merged manifest,
netstats/logs, before/after model listings, negative-case log excerpts.

**Result (device-verified 2026-11-30, <device-model> / Android 17 / uid <app-uid>):**

| Check | Observed |
|---|---|
| Full JVM suite | `:app:testOnlineDebugUnitTest` **272 tests, 0 failures**, 34 suites |
| Lint / build | `:app:lintOnlineDebug` **0 errors** (57 warnings); `assembleOnlineDebug` + `assembleOfflineDebug` succeed |
| Sherpa digests | encoder `8bdac288f369aa94ee2194059238c465ed82ea9d47ee8fa4a8c0a891873e462f` (112,442,483 B), decoder `710ccf890e10f3faa15f51ec346081a2723c9f3adb6e4da81c6573a5a6f877fb` (262,223,042 B) — device SHA-256 equals the pinned upstream LFS values |
| Vosk digest | `am/final.mdl` exactly 73,728,293 B; Vosk publishes no per-file checksum → size-verified, hash **Unverified** (not invented) |
| Positive SAF import | real `vosk-model-en-us-0.22-lgraph.zip` (130,557,655 B) → `I/Adam: MODEL smoke pass vosk-model-en-us-lgraph`; Vosk read `…/vosk-model-en-us-lgraph.staging/ivector/final.ie`; toast “Model imported, verified, and activated.”; target replaced, `final.mdl` still 73,728,293 B; `.staging`/`.import` gone |
| Negative import | `bogus-vosk-model.zip` (153 B, valid zip, only `README`) → “install failed” with `Staged model failed verification: missing=[…17 files…] failed=[]`; old profile untouched (12:21 mtimes, `final.mdl` 73,728,293 B); `.staging` deleted on the rebuilt APK |
| Offline import | airplane mode ON (`airplane_mode_on=1`, `Active default network: none`) → same import still `MODEL smoke pass`; model replaced at 14:25. Import needs no network |
| Zero network when verified | `dumpsys netstats detail` for uid <app-uid> is **byte-identical** before/after a force-stop + 25 s launch; only the 2026-11-25 provisioning buckets remain (525,412,597 B rx = the sherpa download), current bucket 0 B. No `HTTP`/`OkHttp`/`DOWNLOADING` log lines |
| Merged manifest | online APK: `INTERNET` + `ACCESS_NETWORK_STATE`; **offline APK: neither** |
| Post-import status | Vosk ready (204.1 MB), Whisper ready (358.7 MB), Silero VAD ready; KWS and Gemma not installed |
| LLM 401 (device) | service running with `llm_enabled=true` → `W/Adam: Model provisioning failed (LLM): HTTP 401`; UI panel “Optional AI model install failed” → source URL → **“HTTP 401”**; `llm.staging` empty, no `.partial` promoted, Vosk/sherpa intact. Root cause: the pinned `.../Gemma3-1B-IT/resolve/main/gemma3-1b-it-int4.task` is **HTTP 401** on the gated repo and that filename does not exist (real files are `Gemma3-1B-IT_*_q4_*.task`) — recorded as a Task 13 gated-onboarding item |
| Same-size corruption (device) | 554,661,243 B wrong-content `.task` (exactly the pinned Gemma size) SAF-imported → `W/Adam: Model provisioning failed (LLM): Staged model failed verification: missing=[] failed=[gemma3-1b-it-int4.task]`; old profiles untouched, `.import` gone |
| Cancel preserves profile (device) | 20 GB SAF `.task` import → tap STOP mid-copy → `I/Adam: STOP requested (started=true)` → `GEN explicit-cancel new=1 hadActive=false` → `I/Adam: Model provisioning canceled (LLM)`; `llm.import` deleted, free space restored to 94 GB, sherpa (358.7 MB) and Vosk (204.1 MB) untouched |

Registry / digest source: sherpa release `d9533f69affd85061aee349af7fea5cb2996dbbe` (HF LFS pointers), Gemma `a9bd85643f05cdb1e5cd5af7ba4e74b0e8210ca0` (published LFS SHA-256), MLC `7690aaaa46df36b1be0fe93b9c9abac0497eff6c`; Vosk 0.22 (alphacephei named release, exact bytes only). KWS/MLC/Gemma-file entries without an upstream per-file digest stay size-verified until one is published.

Three defects were found **only** on hardware and fixed: the import chooser used `setItems` + `setMessage` and rendered **no option rows** (now a custom `dialog_import_model.xml` with one button per format); the chooser was never dismissed before the SAF picker opened (now dismissed in `choose()`); and a rejected import left a ~200 MB `.staging` dir (now deleted in `finally` when activation did not happen).

Honest gaps after the 2026-11-30 device pass: **cancel-preserves-profile**, **same-size corruption** and **401** are now device-reproduced (rows above). The remaining guarantees stay **JVM/contract-covered** and structurally enforced: interrupted download / premature-EOF and low-space have no practical device trigger this pass (the gated LLM URL 401s instantly; every other model is already installed), and `MODEL smoke skipped` is not device-observed (it only fires for a verified-but-skipped LLM, and no lawful Gemma `.task` exists yet — see Task 13, gated onboarding). All are covered by `HttpDownloadContractTest`, `ProvisionVerifierTest`/`ProvisionBudgetTest` and `CancelSignalTest`.

**Task 9 — closed.** The three previously-honest device gaps (401, same-size corruption, cancel-preserves-profile) are now device-verified; the remaining checks are recorded as JVM-covered, not silently assumed.

---

### Task 10 — evaluate one real mobile STT branch at a time

**Goal:** choose the smallest candidate that meets held-out command/entity and
mobile budgets on the actual phone.

- Keep Vosk and sherpa Whisper Small.en as references, not mandatory defaults.
- Branch A (least change): pinned sherpa 2.0.1 AAR + endpointed English
  Moonshine tiny v2 (encoder/decoder/tokens via
  `OﬄineMoonshineModelConfig.mergedDecoder`; 44,243,206 bytes).
- Branch B: Moonshine Streaming 0.1.5 with the supplied-audio Transcriber and
  Adam's audio owner; eight core files; 45,233,659 bytes (Tiny); never load
  streaming files into sherpa's offline config; deduplicate segment IDs;
  never execute partials.
- Branch C: sherpa online Zipformer 20M (then June26) with matching
  modelType/files; hotwords only with `modified_beam_search`, BPE, and
  `bpe.vocab`.
- Hindi/Hinglish: evaluate multilingual Whisper tiny/base (`hi` vs `auto`,
  `translate=false`); English-only `.en` is wrong.
- Verify real licenses/manifests and debug/release loads; same-PCM outputs;
  no canned success when files are missing.

**Measure:** WER/CER, supported semantic intent exactness, critical entity
exactness, abstention/clarification, false actionable negatives, cold load,
last-sound→final p50/p95, memory, and stability. Record device/OS/ABI/model
revision/settings/routes.

**Pass:** exact real model/license/runtime manifests; debug and release load;
held-out results favor the chosen candidate; missing artifacts stay
unavailable.

**Progress (2026-11-30):**
- Runtime upgraded to the pinned sherpa-onnx **v2.0.1** (`com.github.k2-fsa.sherpa-onnx:sherpa-onnx:v2.0.1`; JitPack also publishes v2.0.2). Existing Whisper small.en + KWS paths compile unchanged; full JVM suite green; both APKs assemble. In 2.x `OfflineRecognizerResult.text` is non-null (two benign warnings remain in `SherpaEngine`).
- Evaluation core added (pure, JVM-tested): `diagnostics/EvalMetrics.kt` (normalised WER/CER, corpus rates from summed edits, nearest-rank percentile) and `diagnostics/TranscriptionEval.kt` (intent exactness, entity exactness, abstention recall, false-actionable-negative vs missed-action). Tests `EvalMetricsTest`, `TranscriptionEvalTest`.
- **Branch A wired** (evaluation-only, off the production path so routing is unchanged until it wins): `ModelDownloader` (constants + `ensureMoonshineModel()` / `existingMoonshineModelDir()`), `ModelRegistry.SHERPA_MOONSHINE`, `SherpaModelFactory.buildMoonshineRecognizer()`, `NativeModelSmoke.probe(model, dir)` dispatch. Real artifacts (HF `csukuangfj2/sherpa-onnx-moonshine-tiny-en-quantized-2026-02-27`): `encoder_model.ort` 13,281,600 sha256 `94e90a46…34f221`, `decoder_model_merged.ort` 30,412,256 sha256 `cf524c48…4708a0`, `tokens.txt` 549,350 (no published digest) — total **44,243,206 B**.
- **Branch artifact inventory (real sizes):** B — Moonshine Streaming 0.1.5 (Tiny) ≈45,233,659 B / 8 files; runtime is the separate Useful Sensors `moonshine-voice` AAR, investigated and **blocked by an ONNX Runtime soname clash** (details below). C — `sherpa-onnx-streaming-zipformer-en-20M-2023-02-17.tar.bz2` 127,887,156 B (archive incl. fp32 + test wavs); the app pins the int8 HF files instead = **43,649,301 B** total. Hindi — multilingual `sherpa-onnx-whisper-tiny` int8 = **103,609,903 B** (archive is 116,204,861 B incl. fp32).
- **Branches now wired (all off the production service path; routing unchanged until a candidate wins):**
  - A — Moonshine tiny v2 offline (`buildMoonshineRecognizer`).
  - C — sherpa **online** Zipformer en 20M (`buildOnlineZipformerRecognizer`, greedy search + endpointing; `SherpaOnlineTranscriber` streams frames, cuts endpoint segments, flushes EOF, deduplicates — never executes partials).
  - Hindi/Hinglish — multilingual Whisper tiny (`buildMultilingualWhisperRecognizer(dir, language)`; `transcribe` task only, never translate).
  - References — Vosk and Whisper small.en.
  - Shared hardened provisioning `ensureHfProfile(...)` (staged per-file resumable download → manifest verify → native smoke → atomic activate) backs `ensureZipformerModel()` and `ensureMultilingualWhisperModel()`; `NativeModelSmoke.probe(model, dir)` now dispatches all four ASR variants by id.
  - Registry entries: `SHERPA_ZIPFORMER` (revision `d42f2d9f…`, Apache-2.0) and `SHERPA_WHISPER_MULTILINGUAL` (revision `65176e2d…`), with upstream LFS SHA-256 for the onnx files and `Unverified` (no published digest) for `tokens.txt`.
- **On-device harness (Task 10):** `EvalCorpus` (pure TSV parser, JVM-tested), `EvalTranscriber` (Vosk / sherpa-offline / sherpa-online), `EvalCandidates` (only installed models, no network), `EvalRunner` (decodes + canonicalises audio once, runs each candidate on its own single thread, routes through the production `DeterministicRouter`, scores WER/CER/intent/entity/abstention/false-actionable/missed + cold load + p50/p95, writes `eval/report-<ts>.txt`), two Diagnostics buttons (Provision eval models / Run evaluation).
- **Device evidence (<device-model> / Android 17 / arm64-v8a, uid <app-uid>):**
  - Provisioned Branch A, C and Hindi through the hardened path; logcat: `MODEL smoke pass sherpa-moonshine-tiny-en`, `MODEL smoke pass sherpa-zipformer-en-20m`, `MODEL smoke pass sherpa-whisper-tiny-multilingual`.
  - On-device file totals match the registry exactly: Moonshine 44,243,206 B; Zipformer 43,649,301 B; multilingual Whisper 103,609,903 B.
  - Harness ran end-to-end with all five candidates; wrote a report with device/OS/ABI header and per-case rows.
- **Synthetic smoke only (NOT authoritative):** the four corpus clips are Windows SAPI TTS, clearly labelled in `corpus.tsv`. They prove the plumbing (decode → recognise → route → score → report) and that every branch loads, but their WER/CER/intent numbers MUST NOT be used to choose a branch. Runtime observation from that smoke: cold load ≈0.3–1.8 s and p50 decode ≈29–770 ms differ by branch as expected; Branch C's 20M streaming model produced weak text on the synthetic voice and needs real-speech validation/tuning before any conclusion.
- **Branch B (Moonshine Streaming 0.1.5) — investigated, not integrable into this APK (hard, reproducible blocker):**
  - Artifact: `ai.moonshine:moonshine-voice:0.1.5` on Maven Central (MIT, `moonshine-voice-0.1.5.aar` 24,321,396 B). Public API is usable for supplied audio: `Transcriber.loadFromFiles(dir, arch)` + `transcribeWithoutStreaming(float[], sampleRate)`; expected files `encoder_model.ort`, `decoder_model_merged.ort`, `tokenizer.bin`. Model provisioning goes through `download.moonshine.ai` via okhttp + androidx.work (`AssetDownloader`/`CatalogLoader`), not a sherpa tar.
  - **Fatal clash:** both `moonshine-voice-0.1.5` and `sherpa-onnx-v2.0.1` ship `jni/arm64-v8a/libonnxruntime.so` (6,291,928 B vs 22,249,560 B — two different builds; moonshine's is a custom `moonshine-ort-wasm/build-android-arm64-v8a` ORT). A real `:app:assembleOnlineDebug` fails with: `2 files found with path 'lib/arm64-v8a/libonnxruntime.so'` from the moonshine and sherpa transforms. Both `libsherpa-onnx-jni.so` and `libmoonshine.so` declare `DT_NEEDED libonnxruntime.so`, so a single process can only bind one ORT; `packaging.jniLibs.pickFirsts` would silently force one runtime under both JNIs — an unsupported ABI mix that would break whichever branch loses (one ORT build lacks the other's ops). Not shippable into the production APK.
  - Also note the tokenizer differs: the sherpa-converted Moonshine model (Branch A) ships `tokens.txt`, while moonshine-voice expects `tokenizer.bin`; the artifacts are not interchangeable.
  - Clean remediation paths (not done, need a decision): (a) a dedicated Branch-B-only eval APK/build variant that excludes sherpa-onnx, run as a separate process (each process gets its own ORT), then compare its report side-by-side; (b) a renamed/namespaced ORT build for one runtime (needs native build tooling); (c) treat Branch B as out of scope — the streaming use case is already covered by Branch C (sherpa online Zipformer), which loads cleanly alongside Whisper/Moonshine-offline in one process.
  - Dependency change was added, the collision reproduced, and then reverted; `assembleOnlineDebug` is green again and the APK no longer contains the moonshine JNI libs.
  - **Decision (user, 2026-11-30): Branch B is out of scope — documented blocker only, no separate eval APK built.** Streaming remains covered by Branch C.
- **Not yet done:** Package release R8 load not yet exercised (release APK is unsigned by default). Authoritative held-out WER/intent run.
- **Blocked on user:** held-out speech recordings (user records later). The synthetic clips and their reports were deleted from `/sdcard/Android/data/com.adam.assistant/files/eval/` after the smoke run, so the eval folder is now empty and no TTS-derived number persists. WER/intent numbers must not be produced from TTS audio.
- **How to supply the authoritative corpus when ready** (no code change needed — a concrete recording script is committed at `docs/task10-record-script.md` with the machine-readable corpus at `docs/task10-corpus-template.tsv`):
  - Put files in `/sdcard/Android/data/com.adam.assistant/files/eval/`.
  - `corpus.tsv`, one clip per line, TAB-separated: `id <TAB> audio.wav <TAB> reference text <TAB> ACTION <TAB> target <TAB> k=v;k=v`. `#` starts a comment line.
  - `ACTION` = an `AssistantCommand.Action` name, or `NONE` for an utterance that must abstain. `-` means "don't assert" for target/params.
  - Audio may be any PCM16 WAV (any rate/channels; it is downmixed and resampled to 16 kHz mono once before every branch sees it). Record natural command-style speech on the phone itself, several speakers/takes, and include both actionable commands and non-commands (questions, chatter) so abstention is exercised.
  - The harness runs every installed candidate on the whole corpus. To judge Hindi/Hinglish, provide a separate Hindi clip set (the tiny multilingual model will — correctly — score poorly on English clips; that is expected, not a bug).
  - Then tap **Run evaluation** in Capture diagnostics. The report is written to `eval/report-<ts>.txt` and shown on screen. Only then are the WER/CER/intent/entity numbers authoritative, and they must be recorded in this section with device/OS/ABI/model revision.
- **Status: ON HOLD pending user recordings (2026-11-30).** User asked to be told how/where to record and then pause. The scaffold (harness, models, script, template) is ready; no authoritative numbers exist and none will be reported until real speech is supplied.

---

### Task 11 — offline TTS and half-duplex audio

1. Select an installed voice for the user's language with
   `isNetworkConnectionRequired=false`; exclude not-installed features; await
   language/voice configuration and inspect support codes. Provision missing
   voices only by a deliberate supported flow. Silent/haptic fallback is valid
   and must be truthful.
2. Airplane mode, fixed non-sensitive phrase: playback works offline or the app
   says it is falling back silently. Engine name/locale alone is not proof.
3. Serialize TTS through one listener and unique IDs; filter every terminal
   callback. Timeout/cancel stops playback and releases focus.
4. Default half-duplex with touch Stop; measure acoustic tail before capture;
   do not assume AEC.
5. Concurrent speech, old stop/error callbacks, and cancellation must not
   finish another utterance or continue audio after Stop.
6. TTS speaking “Adam”/wake phrases must yield no executable plan.
7. Test cues on/off and headphones; check route changes.

**Pass:** cold airplane-mode phrase works or truthful silent fallback; no
cross-utterance completion; no post-stop audio; no self-triggered command.

---

### Task 12 — lifecycle and mobile resource limits

Test API 26 (emulator) and API 34+ (phone) separately; label unavailable APIs
as untested.

1. Keep microphone FGS declarations. Start optional background capture only
   from a visible authorized interaction; promote to foreground before heavy
   work; catch platform start/security failures.
2. API 31 background-start exemptions and API 34 while-in-use mic rules are
   separate. Accessibility/FGS/overlay grants no unlimited mic/activity rights.
   No boot/job/accessibility-reconnect auto-listening.
3. Prefer non-sticky PTT; null restart/process death never replays actions.
4. API 33 notification permission: denial still leaves PTT usable; drawer
   notification is hidden. Provide an ongoing privacy-safe Stop control.
5. System Stop may kill without cleanup; next launch must start stopped.
   Background-launch denial → deliberate foreground/notification handoff, not
   an invisible overlay.
6. Idle PTT: no recorder, inference loop, wake lock, or screen scanning.
7. Bound capture duration, queues, context, concurrent workloads, and resident
   models. Respond to thermal/power saver/memory pressure by reducing optional
   work, not blanket exemptions.
8. Inspect actual mic/Bluetooth routes and disconnects with API guards; do not
   force call mode globally.
9. Measure PSS/RSS, battery, thermal, idle cost; run sustained sessions.

**Pass:** no implicit restart, hidden listening, or post-stop plan; permission
denial does not break typed/PTT use; route loss and interruptions are handled
honestly.

---

### Task 13 — optional LLM on device

1. Keep default OFF; ON_DEMAND and opt-in warm are separate; never await
   provisioning/loading before deterministic readiness; failures abstain.
2. Preserve a lawfully installed working MediaPipe 0.10.27/Gemma pair while
   hardening serialized generation, cancellation, and release. Apply actual
   output/context bounds (the 256-output constant is unused; 2048 maxTokens is
   total context). Do not guess cancellation APIs or close an active native
   object unsafely.
3. Handle gated Gemma 401/403 through lawful license onboarding/import; never
   bypass or embed tokens.
4. Pin LiteRT-LM 0.19.0; verify compiler/ABI/minSdk/native compatibility,
   feature-flag migration, and keep automatic tools off. Evaluate at most one
   justified alternative (Gemma 1B/Qwen3-0.6B `.litertlm`, or pinned llama.cpp
   with Qwen2.5-0.5B-Instruct Q4_K_M GGUF). Qwen3 thinking must be disabled via
   verified runtime/template control.
5. Held-out typed and ASR-text comparison with LLM OFF: the optional model must
   improve useful proposals without violating safety/resource budgets. Record
   cold/warm memory/latency/cancel on the phone, never desktop/emulator
   numbers as phone evidence.
6. A hardcoded 0.8 is not safety confidence.

**Already done:** strict schema rejection, reserved-key stripping, default OFF,
policy/consent gating.

---

### Task 14 — stage-separated tests and measured promotion gates

Build three independent tools and keep their diagnoses separate:
1. typed parse/dry run;
2. approved local capture/replay;
3. mock executor.

Diagnosis rules:
- wrong saved waveform → capture/endpoint/route
- complete waveform, wrong raw text → ASR/settings/model
- correct typed text, wrong plan → parser/policy
- correct validated plan, wrong observed result → adapter/platform

Test assets: synthetic contacts/content; app-owned screens with duplicate
labels and editable fields; 20–30 useful command types with repetitions per
session and separate held-out sessions; user language/accent only with consent;
pauses/quiet/noise; negation; missing slots; confirmation; unsupported
compounds; silence; background voices; own TTS; canceled clips. No real
send/call is an assertion.

Score separately: raw/normalized WER/CER, supported semantic intent exactness,
critical entity exactness, abstention/clarification, false actionable
negatives, clipping, wake metrics, verified result category; cold load,
last-sound→final p50/p95, parsing/action timing, streaming backlog/RTF, PSS/RSS,
thermal/battery/idle, cancellation quiescence.

Provisional targets (not achieved results): ≥95% held-out supported intent,
≥98% critical entity exactness before correction/clarification, zero
unauthorized executor calls in safety regressions, p95 ≤ 2 s last sound→final,
RTF < 1 without sustained queue growth. Agree resource/power budgets after
measuring the phone. Run 100 repeated decodes and stop/start/cancel cycles.
Fail-closed recipient/consent correctness is mandatory regardless of aggregate
scores.

Delivery: changed files, exact commands/results, real manifests/licenses/digests,
redacted phase traces, replay instructions, observed phone metrics, and an
explicit untested/unsupported list. Exported diagnostics must contain none of
the fixture transcript/body/recipient strings. Never claim sent/playing/total
control or achieved accuracy without independent support.

---

### Task 15 — VAD and wake only after 14 passes

1. Run validated VAD in shadow mode against retained PCM before it cuts audio.
   Unavailable is not probability zero.
2. Use correct window/context, recurrent reset, stateful segment API; tune
   onset/pre-roll, minimum speech, pauses/hangover, message duration on held-out
   data.
3. If wake is desired: fix dormant KWS model-tokenized keywords, complete
   artifact validation, readiness/decode/reset loop, and metadata/modelType
   before instantiation. Start opt-in “hey adam”/“ok adam”; bare “adam” is an
   explicit false-wake tradeoff.
4. One PCM ring-buffer owner bridges wake to command; re-transcribe preserved
   command audio with the selected ASR (never promote Vosk remainder text).
   Remove wake only by identified leading token span.
5. Acceptance: one-breath wake+command, pause-after-wake, cue-delayed command,
   short “no”, local names, long dictation, negative TV/TTS clips. Partials and
   stale finals never act. Report misses/false wakes per measured negative
   duration and idle energy.
6. Full-duplex barge-in stays OFF until own-TTS/route/volume negatives pass.
   KWS is not AEC or speaker verification.

---

## 4. Hard rules for the next agent

- Do not invent checksums, device results, performance numbers, or “working APK”
  claims. Cite the command/log/screenshot that produced each number.
- JVM tests (`unitTests.isReturnDefaultValues = true`) do not prove Android
  adapter correctness.
- WhatsApp is draft-only; never press Send in tests. Spotify is open/search,
  never auto-play. No real calls/purchases/destructive settings.
- Never enable dormant MLC, fake JNI/model results, or report success from a
  dispatched intent/click alone.
- Keep `local.properties` and the model/replay evidence out of git.
- Do not commit or push unless the user asks.
- The strict offline flavor cannot make third-party apps (WhatsApp delivery,
  Spotify remote) work offline; Adam itself makes no network calls there.
- `ai_implementation_tasks.pdf` is gitignored — copy it manually to the new
  clone (or `git add -f` it) if it is not already in the remote.
- MLC AAR is optional and absent; the app runs without it.

## 5. Recommended first pass on the phone

1. Build + unit tests + lint on the new machine.
2. Install online debug; permissions; accessibility; clean state.
3. Task 6: done and device-verified (see the Task 6 table).
4. Task 7: done and device-verified (see the Task 7 table); proceed to Task 8.
5. Task 8: capture 3 clips + replay + fixtures; verify no side effects.
6. Task 9: real manifests, SAF import, offline APK, negative provisioning.
7. Then 10 → 11 → 12 → 13 → 14 → 15 in order, recording evidence as you go.
