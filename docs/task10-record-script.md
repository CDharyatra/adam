# Task 10 — how and where to record the held-out corpus

This is the **recording script** for the on-device STT branch evaluation. It is
not a results file and contains no WER numbers. Read one line per clip, in the
order below, and the harness gets a fair, identical corpus for every branch.

## What the audio is for

Each clip is fed byte-for-byte to every installed STT branch (Vosk, Whisper
small.en, Moonshine tiny, Zipformer 20M streaming, Whisper tiny multilingual).
The recognised text then goes through the real `DeterministicRouter`, and each
branch is scored on WER/CER, intent exactness, abstention and entity spot-checks.
Only clips you record count as authoritative; TTS audio never does.

## Where to record

- **Record on the phone itself** (a phone mic is the deployment condition).
  Any recorder works: Samsung **Voice Recorder** (preinstalled), or Adam's own
  **Capture diagnostics** screen.
- **Final resting place** is the eval folder on the phone:
  `/sdcard/Android/data/com.adam.assistant/files/eval/`
  Android restricts apps' access to `Android/data`, so the easiest path is: you
  record, then **I pull the files over `adb`, convert them with `ffmpeg` to
  canonical 16 kHz mono PCM WAV, name them `c01.wav … c36.wav`, generate
  `corpus.tsv`, push everything into that folder, and run the evaluation.**
- You do **not** need to rename or convert anything — I handle format and naming.

## How to record (one take per line, in order)

1. Quiet room, phone held about 15–20 cm from your mouth, normal speaking voice
   (not shouted, not whispered). Keep each clip roughly 1–4 seconds.
2. Record **one line per file**, in the exact order of the table below. Start a
   new recording for each line; don't merge lines into one file and don't skip.
   Say the phrase naturally — you don't have to say it identically to the text,
   but keep the same meaning and the same key words (app names, "Rohan", numbers).
3. As soon as you finish, just tell me: "recordings done" (and where the
   recorder saved them, if not the default). I'll do the rest.
4. If possible, record the whole set **twice**: once by you and once by a second
   person, so the corpus has more than one speaker. If only you, that's fine for
   a first pass — just note it.

Tip: the phrase list deliberately mixes commands with non-commands. The
non-commands (lines 31–36) exist so "false actionable negative" — the assistant
turning chatter into an action — is actually measured.

## What each line says (36 clips)

| # | Say exactly this | Expected action | Target asserted |
|---|------------------|-----------------|-----------------|
| c01 | open spotify | OPEN_APP | spotify |
| c02 | launch whatsapp | OPEN_APP | whatsapp |
| c03 | open youtube | OPEN_APP | youtube |
| c04 | open chrome | OPEN_APP | chrome |
| c05 | call Rohan | MAKE_CALL | rohan |
| c06 | call Rohan on his phone | MAKE_CALL | rohan |
| c07 | send a message to Rohan saying I will be late | SEND_MESSAGE | rohan |
| c08 | message Rohan that I am on my way | SEND_MESSAGE | rohan |
| c09 | open google dot com | OPEN_URL | — |
| c10 | search the web for the weather in Mumbai | SEARCH_WEB | — |
| c11 | set an alarm for seven in the morning | SET_ALARM | — |
| c12 | wake me up at six thirty | SET_ALARM | — |
| c13 | set a timer for ten minutes | SET_TIMER | — |
| c14 | add a calendar event lunch with Neha tomorrow at one | ADD_CALENDAR_EVENT | — |
| c15 | write an email to my manager about the meeting | SEND_EMAIL | — |
| c16 | take a photo | TAKE_PHOTO | — |
| c17 | navigate to the airport | NAVIGATE | — |
| c18 | open settings | OPEN_SETTINGS | settings |
| c19 | turn the volume up | ADJUST_VOLUME | — |
| c20 | what is twelve times eight | CALCULATE | — |
| c21 | make a note to buy milk | NOTE | — |
| c22 | open the notifications | OPEN_NOTIFICATIONS | — |
| c23 | close the notifications | CLOSE_NOTIFICATIONS | — |
| c24 | scroll down | SCROLL | — |
| c25 | go back | BACK | — |
| c26 | go home | HOME | — |
| c27 | show recent apps | RECENTS | — |
| c28 | read the screen | READ_SCREEN | — |
| c29 | reply saying okay | REPLY | — |
| c30 | play some music on spotify | PLAY_MUSIC | — |
| c31 | what is the weather today | NONE (abstain) | — |
| c32 | how are you doing | NONE (abstain) | — |
| c33 | tell me a joke | NONE (abstain) | — |
| c34 | I am feeling tired today | NONE (abstain) | — |
| c35 | thank you so much | NONE (abstain) | — |
| c36 | let us go for a walk later | NONE (abstain) | — |

The machine-readable version of this table is `docs/task10-corpus-template.tsv`.
When you hand me the recordings, that file becomes the graded corpus with only
the audio filenames replaced by the real ones.

## Honest scope notes

- The harness runs **every** installed branch on the whole corpus. To judge
  Hindi/Hinglish you'd need a separate Hindi clip set; the tiny multilingual
  model will — correctly — score poorly on English clips.
- Intent misses can come from either the STT layer or the deterministic router.
  Because WER/CER are pure STT, **compare branches on the same corpus** and treat
  WER/CER as the primary branch signal; intent exactness is the end-to-end view.
- Entity exactness is only meaningful where a target is asserted (the column
  above); the rest is a spot-check. Expand targets once a branch is chosen.