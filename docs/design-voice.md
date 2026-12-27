# Adam voice: design (Phase 2, awaiting approval)

Date: 2026-12-27. Background and evidence: [research.md](research.md).
**Nothing here is built or measured yet.** Latency and memory figures are
estimates.

## Goal

A private, hands-free, interruptible voice assistant on this laptop that works
with the network off. Later, the phone talks to it over the local network.

Non-goals for now: the phone client, changing the Android app, languages other
than English, screen/UI automation.

## (a) Cascade or (b) speech-to-speech?

| | (a) VAD → STT → LLM → TTS | (b) Native speech-to-speech (Moshi etc.) |
|---|---|---|
| Latency | ~0.7–1.5 s (estimate) | Lowest, ~0.2 s class |
| Quality | Good reasoning from a 4B LLM; voice is plain | Natural overlap and prosody; weaker reasoning |
| Memory | ~4 GB GPU | 12–24 GB GPU |
| Tool calling | Mature | Moshi: none |
| Swap parts | Each stage separately | All or nothing |

**Recommendation: (a).** (b) does not fit a 6 GB card.

## Approaches to building (a)

1. **Small pipeline of our own in Python (recommended).** asyncio, a few worker
   threads, one interface per stage. Full control of echo, barge-in and
   latency; no cloud SDKs to audit. More code for us.
2. **Build on Pipecat.** Turn strategies and interruption come ready. Much
   larger dependency tree, its local echo handling is thin, and offline proof
   is harder.
3. **Run huggingface/speech-to-speech and add tools.** Quickest demo; large
   codebase built around a realtime server, and harder to make ours.

## Models (all loaded together)

| Stage | Choice | Runs on | Download | Licence | Alternative |
|---|---|---|---|---|---|
| Echo cancel | WebRTC AEC3 (`pywebrtc-audio` 0.2.0) | CPU | <5 MB | Apache-2.0 wrapper | headset (no echo) |
| VAD | Silero VAD | CPU | ~2 MB | MIT | |
| Turn end | Smart Turn v3.2 | CPU | 9 MB | BSD-2 | silence timer |
| Wake word | sherpa-onnx KWS 3.3M, "hey adam" | CPU | 18 MB | Apache-2.0 runtime; model licence to confirm | trained openWakeWord |
| STT | Nemotron Speech Streaming EN 0.6B int8 (sherpa-onnx 2.0.4) | CPU | 662 MB | NVIDIA Open Model | Parakeet TDT 0.6B v2 int8, 660 MB, CC BY 4.0 (not truly streaming) |
| LLM | Qwen3.5 4B Q4_K_M, thinking off (llama.cpp server) | GPU | 2.74 GB | Apache-2.0 | Qwen3.5 2B; Gemma 4 E2B; your installed qwen3:4b |
| TTS | Kokoro 82M | CPU first, GPU if too slow | ~350 MB | Apache-2.0 weights; **GPL phonemizer** | see decision 1 |

Also: llama.cpp CUDA build ~0.6 GB, Python packages ~0.5 GB.
**Total download about 4.8 GB**, all on D:.

Memory estimate: GPU 3.5–4.2 GB for the LLM with an 8k context (only 3.8 GB was
free today, so close GPU-hungry apps); system RAM 2–3 GB for STT, TTS and the
rest.

Why llama.cpp over your Ollama: it is a single local server with no update
checker or cloud models, which makes the offline claim easier to prove. The LLM
sits behind an OpenAI-style interface, so Ollama stays a config change away.

## Architecture

```
 mic ─► AEC3 ─► 16 kHz frames ─┬─► wake word  (only when idle)
          ▲                    ├─► Silero VAD ─► Smart Turn ─► turn events
          │ reference          └─► streaming STT ─► partial / final text
          │                                              │
 speaker ◄┴─ playback queue ◄─ TTS ◄─ clause splitter ◄─ LLM ◄─► tools
                                                                  │
             controller: state machine + generation counter   memory (SQLite)
```

One Python process plus the llama.cpp server bound to 127.0.0.1. The audio
callback only copies frames. Inference runs in worker threads. Everything
produced for a turn carries its generation number; an interruption increments
it, so stale text and audio are dropped.

## Interfaces

```python
AudioIO:   frames() -> AsyncIterator[Frame]; play(chunk); pause(); resume(); flush()
WakeWord:  feed(frame) -> bool
VAD:       feed(frame) -> float
TurnModel: is_complete(audio) -> float
STT:       start(); feed(frame) -> Partial | None; finish() -> str
LLM:       stream(messages, tools) -> AsyncIterator[TextDelta | ToolCall]
TTS:       synthesize(text) -> AsyncIterator[AudioChunk]
Tool:      name, description, schema, risk, async call(args) -> Result
```

Models and settings live in `voice/config.toml`. `AudioIO` is the seam for the
phone: a second implementation speaking over WebSocket.

## State machine

```
idle ──wake word / push-to-talk──► listening
listening ──turn complete──► thinking
listening ──8 s silence──► idle
thinking ──first audio──► speaking
thinking ──user resumes──► listening            (same turn reopened)
speaking ──user speech ≥ 300 ms──► interrupted  (playback paused)
interrupted ──real words──► listening           (cancel reply, keep heard text)
interrupted ──noise / nothing──► speaking       (resume)
speaking ──done──► listening                    (8 s follow-up window)
```

**Turn end:** after 200 ms of VAD silence, run Smart Turn. "Complete" → answer.
"Incomplete" → wait, up to 2 s. STT finalising and the LLM request may start
speculatively at the pause; tools never run speculatively.

**Not hearing itself:** AEC3 with the playback signal as reference, barge-in
disabled for the first moments of playback, a minimum speech length, and a
check that the "interruption" is not just Adam's own last sentence.
Push-to-talk (a configurable hotkey) always works.

## Latency budget (estimate)

| Step after you stop talking | ms |
|---|---|
| VAD silence | 200 |
| Smart Turn | 20–50 |
| STT finalise | 100–300 |
| LLM first clause (~10 tokens) | 300–600 |
| TTS first clause on CPU | 300–700 |
| Playback buffer | 30–60 |
| **Total** | **~950–1900** |

**The 1 s target is not guaranteed.** TTS and the LLM are the risks. Levers, in
order: speculative start at the pause, a short first chunk, LLM prompt caching,
TTS on GPU, the 2B model. Every turn logs a per-stage timeline.

## Tools (first five proposed)

| Tool | Example | Asks first? |
|---|---|---|
| Time, date and date maths | "what day is it… and tomorrow?" | no |
| Timers and reminders (spoken) | "remind me in 10 minutes" | only to delete |
| Notes and memory | "remember that…", "what did I note?" | to delete |
| Open app or website (allowlist) | "open Spotify" | no |
| Volume and media keys | "pause the music" | no |
| WhatsApp and email drafts (added 2026-12-27) | "message Sam saying hi" | repeats the name back; you press Send |

Consent follows Adam's existing rules: it is bound to the exact action and
arguments, expires, is cleared by interruption or cancel, and "yes, but don't"
is not a yes. Tool arguments are schema-validated; anything malformed does
nothing. No shell or file-deletion tool.

**Long-term goal (2026-12-27):** control the whole laptop by voice. The tools
above do not get there. A later step, designed and approved separately after
milestone 6, would add window, app and UI control.

**Last, after everything else (requested 2026-12-27):** personalisation. Adam
remembers preferences, corrections, names and custom commands locally and
adapts its replies. It changes stored data and settings, not its own code or
model weights. To be designed separately.

## Fit with the existing repo

New folder `voice/` (Python) on branch `voice-assistant`. The Android app is
untouched. Adam's routing patterns, confirmation rules and honest result
wording are reimplemented in Python. This replaces the old Task 10–15 plan for
the laptop.

## Offline and privacy

- One setup command downloads pinned models and verifies their SHA-256.
- At run time: `HF_HUB_OFFLINE=1`, no cloud packages, servers on 127.0.0.1 only.
- A test blocks every non-loopback socket and runs a conversation from
  recorded audio; a manual Wi-Fi-off run completes the proof.
- No telemetry. Logs hold timings and lengths, not your words, unless you turn
  that on.
- Phone later: a web page over your LAN, which needs a local HTTPS certificate
  for microphone access, and pairing so other devices cannot connect.

## Milestones (each runnable, tested, measured, committed)

1. **Baseline and skeleton:** download models, time each stage alone on this
   laptop, confirm the model choices. The current Adam can only be timed on the
   phone (it needs `adb` and your voice); otherwise it is reported from code:
   at least 1.2 s before decoding starts.
2. Streaming STT with VAD and turn detection.
3. Streaming LLM into clause-by-clause TTS.
4. Barge-in and echo cancellation.
5. Wake word.
6. Memory and tools. Then README and the offline proof.

Start command: `python -m adam_voice` (with a `start-adam.cmd` wrapper).

Testing: unit tests for the state machine, turn logic, clause splitter and
consent with fake stages; recorded and synthetic audio for stages. **Only you
can verify** live microphone behaviour, false wakes, speaker barge-in and how
natural it feels.

## Risks

| Risk | Mitigation |
|---|---|
| Misses 1 s | per-stage timeline, levers above |
| 6 GB too tight | 2B model, smaller context |
| Speakers defeat echo cancellation | headset; stricter barge-in; push-to-talk |
| Streaming STT too slow on CPU | Parakeet fallback or GPU |
| Wake word misses or false-fires | tune threshold; trained model |
| Small LLM calls tools wrongly | deterministic router first, strict schemas, confirmations |
| English accent accuracy | test on your recordings in milestone 2 |

## Decisions for you

1. **Speech output and GPL.** Kokoro's usual phonemizer (espeak-ng) is GPL-3.0.
   Recommended: use it, since this is for your own use; it would matter if you
   ever distributed Adam. Otherwise: a GPL-free phonemizer (`misaki` without
   the espeak fallback, weaker on unusual words), or Pocket TTS (needs PyTorch
   and a Hugging Face sign-in to download).
2. **STT licence.** Nemotron is truly streaming under NVIDIA's licence;
   Parakeet is CC BY but not truly streaming. Recommended: Nemotron.
3. **The five tools**, or a different set.
