# Voice assistant research (Phase 1)

Date: 2026-12-27. Sources were shallow-cloned and **read, not run**. No install
script or binary from any of them was executed.

**Labels:** *Read* = seen in the source. *Reported* = from a web page or model
card, not checked by us. *Inference* = our conclusion.

## About the `rea` repo

[morluto/rea](https://github.com/morluto/rea) is an MCP/CLI tool for analysing
*built* artifacts (binaries, packaged apps, websites, captures). Its own skill
file says: "Skip REA for ordinary source-repository architecture analysis."
Every project below ships source, so it was not used to analyse them and
`npx rea-agents setup` was not run (it edits the coding agent's configuration).
We borrowed its evidence discipline (the labels above).

## What Adam is today (Phase 0, *Read*)

- Android app (Kotlin). Voice loop in `core/AssistantService.kt`.
- Turn-based: `stt/SttEngine.kt` records until 1.2 s of quiet (fixed peak > 800),
  then decodes the whole clip. 15 s cap.
- Wake word: full Vosk recognition with substring match on "adam".
- TTS: Android system voice, spoken only after the whole reply exists
  (`tts/TtsEngine.kt`).
- Barge-in: only by saying "Adam"; no echo cancellation.
- LLM: optional, off by default, proposes commands; it does not converse.
- Strong and reusable *as design*: deterministic routing, strict JSON schemas,
  consent bound to the exact action with expiry, no false success claims,
  generation IDs that reject late results, redacted logs, checksum-verified
  model provisioning (`llm/DeterministicRouter.kt`, `core/CommandPolicy.kt`,
  `core/AssistantCoordinator.kt`, `llm/StrictJson.kt`).
- Reusable *as code* on a laptop: little. The logic is Kotlin and partly tied
  to Android.

## Machine (*measured*)

Windows 11, Ryzen 7 5800H (8C/16T), 15.3 GB RAM (5.9 free when checked),
RTX 3060 Laptop 6 GB (3.8 GB free when checked), 67 GB free on C:, 825 GB on
D:. Python 3.12, Ollama 0.31.1. Audio includes a Logitech G733 headset.

## Project by project

### huggingface/speech-to-speech (Apache-2.0)
- **Flow/threads (*Read*):** VAD → STT → LLM → processor → TTS, one thread per
  handler joined by `queue.Queue`s (`s2s_pipeline.py:660-666`); an asyncio
  realtime server in front.
- **Cancellation:** a generation counter, `pipeline/cancel_scope.py`. Workers
  capture it and drop stale output. Simple and good.
- **Turn detection:** VAD soft-end, then Smart Turn picks a short or long
  "reopen" window (`VAD/vad_handler.py:610`). Work starts speculatively and is
  discarded if the user resumes (`pipeline/speculative_turns.py`; reopen 800 ms,
  7 s while unanswered).
- **Echo:** WebRTC AEC3 via `pywebrtc-audio`
  (`api/openai_realtime/echo_canceller.py`): timestamps the speaker reference and
  aligns it with mic sample times; requires WASAPI on Windows; falls back to raw
  mic on failure.
- **Barge-in:** longer minimum speech while playing (`barge_in_ms`), optional
  minimum transcribed words, with a false-interruption timeout.
- **Chunking:** LLM output cut into sentences with NLTK; batches of 3 by
  default (good quality, bad first-audio latency).
- **Phone-home:** downloads NLTK data at start (`s2s_pipeline.py:71-75`).

### pipecat-ai/pipecat (BSD-2-Clause)
- **Flow:** typed frames through a chain of `FrameProcessor`s, each with its own
  asyncio priority queue (`processors/frame_processor.py`).
- **Interruption:** an `InterruptionFrame` is broadcast both ways; each
  processor cancels its task and drops queued frames, except ones marked
  uninterruptible (`frame_processor.py:1161`).
- **Turns:** pluggable start/stop strategies (`turns/`). VAD defaults:
  confidence 0.7, start 0.2 s, stop 0.2 s, minimum volume 0.6.
- **Tools:** per-tool cancel-on-interruption and timeouts
  (`services/llm_service.py`).
- **Context:** aggregators keep history and cancel pending function calls.
- **Echo:** none of its own for local audio that we found (relies on the
  transport/browser or commercial filters). *Inference.*
- **Network:** optional Sentry/OpenTelemetry and several Hugging Face
  downloaders; none needed if not enabled.

### pipecat-ai/smart-turn v3.2 (BSD-2-Clause, code and model)
- Audio-only end-of-turn classifier: last 8 s at 16 kHz → Whisper log-mel →
  ONNX, one probability, threshold 0.5. About 9 MB int8 CPU. Falls back to a 3 s
  silence limit (`audio/turn/smart_turn/base_smart_turn.py`).
- *Reported:* tens of ms on CPU; weaker on some non-English languages.

### livekit/agents (Apache-2.0; its turn-detector model has its own licence)
- **Best interruption design (*Read*):** interruption needs ≥0.5 s of speech
  (`voice/turn.py`); playback is **paused**, not killed, and **resumed** if no
  transcript arrives within 2 s (`voice/agent_activity.py:2890-2950`).
- AEC warm-up: interruptions ignored briefly after it starts speaking, so the
  canceller can converge (`agent_activity.py:1826`).
- **History:** only the text actually played is added, flagged interrupted
  (`agent_activity.py:4170-4200`).
- Endpointing 0.5 s min / 3.0 s max delay; preemptive generation.
- Designed around a media server/room. *Inference:* too heavy for us.

### Home Assistant Assist + Wyoming (Apache-2.0 / MIT)
- Staged pipeline (wake → STT → intent → TTS) emitting events; local intents
  can be preferred over an LLM (`prefer_local_intents`). Silence endpoint
  0.25–1.25 s by sensitivity setting (`assist_pipeline/vad.py`).
- LLM tools: a `Tool` with name, schema and `async_call` (`helpers/llm.py:213`).
  A good shape for our tool interface.
- Wyoming: one JSON header line plus optional data and binary payload over TCP
  (`wyoming/event.py`). Useful model for the future phone link.

### OpenVoiceOS ovos-dinkum-listener (Apache-2.0)
- Explicit listener state machine (wake word, recording, sleeping,
  confirmation; wakeword/continuous/hybrid modes) in
  `voice_loop/voice_loop.py`; plugins for VAD, wake word, STT.

### KoljaB/RealtimeSTT and RealtimeTTS (MIT/Apache per repo)
- VAD-gated recorder with pre-roll and a separate realtime-preview
  transcription that is stabilised, then a final pass
  (`RealtimeSTT/core/`). `post_speech_silence_duration` default 0.2 s; optional
  early transcription on silence. Recommends a streaming model for partials and
  a stronger one for finals (*Reported*, README).

### Silero VAD (MIT, code and model)
- Small chunks in, speech probability out, with hysteresis: enter at 0.5, exit
  at 0.35, plus a minimum-silence timer (`src/silero_vad/utils_vad.py`).

### openWakeWord (code Apache-2.0; **pretrained models CC BY-NC-SA 4.0**)
- 80 ms frames, shared embedding backbone plus a small per-word head. No
  "hey adam" model; one must be trained (*Read*, README). livekit-wakeword
  (Apache-2.0, *Reported*) is a training wrapper in the same family.

### sherpa-onnx (Apache-2.0)
- ONNX runtime for streaming and offline ASR, VAD, keyword spotting and TTS.
  Default endpoint rules 2.4 s / 1.2 s of trailing silence, 20 s cap
  (`csrc/endpoint.h`): too slow for us, so we do endpointing ourselves.
- Has two-pass and keyword-spotter examples; Adam already uses it on Android.
- Open-vocabulary keyword spotting: "Hey Adam" needs no training
  (3.3M Zipformer, ~18 MB).

### whisper.cpp (MIT)
- Its `stream` example calls itself "naive": re-transcribes a sliding window
  every 500 ms. Whisper is not a streaming model. Not chosen.

### Moshi (code MIT/Apache; weights CC BY 4.0) and Unmute (MIT)
- Native full-duplex speech model. README: PyTorch needs about **24 GB** of GPU
  memory, no quantisation; bundled command-line clients do no echo
  cancellation; Windows unsupported officially.
- Unmute (cascade around Kyutai STT/TTS) wants at least 16 GB of GPU memory.
- **Neither fits 6 GB.**

### Newer options searched (*Reported*)
NemotronLabs VoiceChat (full duplex with tools, needs far more than 6 GB),
MiniCPM-o 4.5 (12 GB), PersonaPlex, AmphionLive (unverified). Turn detectors:
TurnSense, p99lab turn-1. None changes the recommendation.

## Ideas we will reimplement (no code copied)

| Idea | From |
|---|---|
| Generation counter for cancellation | speech-to-speech |
| Speculative start, reopen if the user resumes | speech-to-speech |
| Timestamp-aligned AEC3 reference | speech-to-speech |
| Short VAD pause + Smart Turn + hard timeout | Pipecat |
| Pause on barge-in, resume on false alarm | LiveKit |
| Keep only the heard text in history | LiveKit |
| Tool = name + schema + async call | Home Assistant |
| Explicit listener state machine | OpenVoiceOS |

## Licence flags (need your decision before use)

| Item | Licence | Where it would matter |
|---|---|---|
| espeak-ng + phonemizer | **GPL-3.0** | Kokoro's usual text-to-phoneme step |
| Piper | **GPL-3.0** | alternative TTS |
| openWakeWord pretrained models | **non-commercial** | alternative wake word |
| Nemotron streaming ASR | NVIDIA Open Model License (not OSI) | recommended STT |
| Pocket TTS weights | CC BY 4.0, gated download | alternative TTS |
| Parakeet | CC BY 4.0 (credit NVIDIA) | alternative STT |
| LiveKit turn detector | LiveKit Model License | not used |

# Laptop and phone agent: existing work (2026-12-27)

Shallow clones, **read, not run**. "Read" below means seen in source or README
at the date given; nothing here was executed or benchmarked by us.

| Project | Licence | Last commit | What it is | What we take | What we avoid |
|---|---|---|---|---|---|
| [microsoft/UFO](https://github.com/microsoft/UFO) | MIT | 2026-10-14 | Windows agent over UI Automation; per-app tool servers; multi-device "galaxy" | *Read:* a `CONFIRM` status on sensitive actions, with the pending batch copied so a yes cannot cover a later one (`app_agent_processing_strategy.py`) | A large framework built around strong models; fit with a 4B model not shown |
| [simular-ai/Agent-S](https://github.com/simular-ai/Agent-S) | Apache-2.0 | 2026-12-26 | Screenshot-driven computer agent | Nothing for now | *Read:* runs model-written Python with `exec` (`gui_agents/s3/cli_app.py:215`) |
| [minitap-ai/mobile-use](https://github.com/minitap-ai/mobile-use) | Apache-2.0 | 2026-12-23 | Multi-agent Android/iOS UI agent | *Read:* a separate goal verifier that judges from the screen and rejects "typed but not submitted" (`agents/verifier/verifier.md`) | Many model calls per step |
| [droidrun/mobilerun](https://github.com/droidrun/mobilerun) | MIT | 2026-12-12 | Phone agent with an on-phone "Portal" (accessibility) app and token | The split: thin service on the phone, brain on the computer | It has a telemetry module (the README says the framework sends none); not checked by running |
| [HKUDS/PhoneCLI](https://github.com/HKUDS/PhoneCLI) | MIT | 2026-12-25 | Turns app navigation into replayable commands | *README:* mapped commands used 17 steps against 32 for vision only (their test). Supports fixed recipes over free clicking | Building maps of whole apps |
| [zoos20/local-ai-phone-assistant](https://github.com/zoos20/local-ai-phone-assistant) | Apache-2.0 | 2026-11-16 | Closest to ours: Android client, local PC brain, confirmations, pinned self-signed certificate. Russian | Certificate pinning with a token; confirmation window | Its internet tunnel |
| [codeWithNitish01/OpenUltron](https://github.com/codeWithNitish01/OpenUltron) | Apache-2.0 | 2026-12-27 | Windows and Android voice agent | Refuses banking and password apps; visible STOP | Cloud model by default; phone link over Tailscale |
| [CursorTouch/Windows-MCP](https://github.com/CursorTouch/Windows-MCP) | MIT | 2026-12-26 | UI Automation tools for agents | Reference for element-based control | *Read:* telemetry on by default (`__main__.py:485`); exposes shell, registry and file tools |
| [home-assistant/intents](https://github.com/home-assistant/intents) | CC BY 4.0 | 2026-12-26 | Sentence patterns for voice commands | A possible source of test phrases | Pattern matching as the main router: the model already chose 20/20 |
| [morluto/rea](https://github.com/morluto/rea) | MIT | 2026-12-27 | Examines built apps (Android, Electron, .NET, websites) | Its evidence labels; later, reading which links an installed app accepts | Not installed: setup changes the coding agent's configuration and adds decompilers. App terms (WhatsApp's among them) may forbid reverse engineering |
| [huggingface/speech-to-speech](https://github.com/huggingface/speech-to-speech) | Apache-2.0 | see above | Voice pipeline | Already studied; Adam's voice layer is built | |

**Conclusion.** No project read here does local voice, laptop and Android with a
small local model and verified actions. Build our own core; borrow the ideas
above; copy no code.
