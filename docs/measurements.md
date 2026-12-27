# Measurements

## Milestone 1: each stage alone (2026-12-27)

Laptop: Ryzen 7 5800H, RTX 3060 Laptop 6 GB, 16 GB RAM. All models loaded at
once. **File-based: no microphone or speaker**, so device and echo-cancel
delays are not included. 10 runs, `python -m adam_voice.bench`, one test clip
shipped with the STT model, ten short questions.

| Stage (ms) | p50 | p95 |
|---|---|---|
| VAD, one 32 ms frame | 0.2 | 0.2 |
| Smart Turn (CPU) | 72 | 100 |
| STT, work per second of audio | 159 | 167 |
| STT finalise | 187 | 199 |
| LLM first token | 159 | 386 |
| LLM first clause | 352 | 514 |
| TTS first clause (CPU) | 961 | 1529 |
| **Estimated end of speech to first audio** | **1749** | **2362** |

The estimate is a sum of the rows plus a fixed 200 ms VAD silence wait, run one
after another. It misses the 1 s target.

- Load time 8.5 s. LLM fully on GPU (33/33 layers).
- GPU memory 4951 of 6144 MiB in use (1704 MiB before loading).
- RAM: speech stages 1.3 GiB, llama-server 4.1 GiB working set. Higher than the
  design's 2-3 GB estimate.

### Where the time goes

TTS. Kokoro on CPU (median of 5, separate script):

| Text | Time to synthesize | Audio |
|---|---|---|
| 5 characters | ~300 ms | 0.7 s |
| 21 characters | ~470 ms | 1.5 s |
| 65 characters | ~940 ms | 3.2 s |

Thread count (4 to 16) changed this by about 10% at most.

Options, not yet built or measured together:
1. Short first chunk (about 20 characters): estimate ~1.25 s total.
2. Overlap STT finalise and the LLM request with the VAD wait (speculative
   start): saves up to about 200 ms.
3. Kokoro on the GPU: not measured; needs an extra download and about 1.2 GB of
   GPU memory is free.

## Old Android Adam (from code, not measured)

It waits for 1.2 s of quiet before decoding starts (`SttEngine.kt`), then
decodes the whole clip, then speaks after the whole reply exists. So its first
audio is more than 1.2 s after you stop. Timing it needs the phone and your
voice.

## Milestone 2: streaming STT, VAD, turn detection (2026-12-27)

`python -m adam_voice.listen`. Tested from audio files; the headset microphone
was opened for 3 s (90 frames, none dropped) without transcribing.

| Input | Result |
|---|---|
| Recorded clip (ships with the STT model) | correct words, shown while "speaking", one turn |
| Synthetic "What time is it?" and two similar | ended about 0.27 s after speech |
| Synthetic "Yes." | judged unfinished, ended by the 2 s timeout |
| Synthetic "I want you to remind me to ⏸ call the bank" | **wrongly split in two** at 0.4, 0.8 and 1.5 s pauses |
| Two other sentences with a mid-sentence pause | kept whole, but ended by the 2 s timeout |

**Turn detection is not validated.** Smart Turn scores swing widely on artificial
audio (faint added noise moved one real clip from 0.80 to 0.37; hard cuts often
score as finished). Real speech with natural pauses is needed before changing
thresholds. Settings can be overridden in `config.toml` under `[turns]`.

### Live test with the user's voice (headset, 9 turns over two runs)

- No turn was split. Smart Turn held the turn open at five mid-sentence pauses
  (scores 0.01-0.45).
- 8 of 9 turns ended as `complete`; one finished question scored 0.28 and waited
  for the 2 s timeout.
- Finishing after the pause was detected took 156-291 ms (includes the turn
  model and STT finalise), on top of about 224 ms of silence.
- Accuracy is not scored: no reference text. "Open" was twice heard as "Opens",
  and at least one person's name looks wrong.

This replaces the synthetic-speech concern above for everyday use; thresholds
are unchanged.

## Milestone 3: streaming replies (2026-12-27)

Synthetic questions fed at real speed through VAD, turn detection, STT, LLM and
TTS together; playback timed without a device (add the sound card's delay).

| End of speech to first audio | |
|---|---|
| median of 8 | **1.57 s** |
| worst of 8 | 1.87 s |

The 1 s target is not met. Roughly: silence wait 0.22 s, turn model and STT
finalise 0.26 s, then LLM first chunk and CPU speech synthesis for the rest.
Typed requests (no listening stages) start speaking after 0.8-1.2 s.

Fixed on the way:
- The recogniser lost the first word unless some silence preceded it (8 of 8
  phrases); it is now given 0.4 s.
- Up to 1 s of silence between chunks: the second chunk is now kept short.

Not tried yet: finalising the transcript during the silence wait, and Kokoro on
the GPU.

## Milestone 4: barge-in and echo cancellation (2026-12-27)

Simulated: real VAD, turn model, recogniser, speech output and canceller, with a
scripted language model, synthetic voices and a mathematical echo (40 ms delay).
Not yet tried with a real voice.

- Echo of synthetic speech reduced 40-55 dB; white noise about 15 dB.
- Echo only, at 0.3 and 1.0 level: no false interruption. Without the canceller
  Adam interrupted itself.
- Interrupting with a sentence: paused 0.38-0.48 s after the voice began,
  cancelled after 0.6-1.3 s.
- Headset case (no echo) with the canceller on: 4 of 5 interruptions were
  missed. With it off: 4 of 4 worked. Hence `--echo auto`.
- Speaker case, a lone "Stop": caught 1 time in 3 in the last run. Longer
  phrases were caught. Saying it again works because Adam has paused.

### After the first live try (2026-12-27)

The user reported that a spoken "Stop" did not stop Adam; a full sentence did.
Added: a stop word is also looked for in the raw microphone audio when the
cleaned audio gives nothing, and Enter or Space stops the reply.

Simulated "Stop" caught, three synthetic voices twice each, by echo level:
0.02: 6/6, 0.1: 5/6, 0.3: 5/6, 1.0: 1/6 (before: 4/6 at the first three).
No false interruption from echo alone. Turning the canceller off instead caught
6/6 but Adam interrupted itself, even at 0.02.

## Quick "stop" on a headset (user's `--debug` run, 2026-12-27)

The user's mic showed two 192 ms bursts while Adam spoke that never paused it:
barge-in needed 256 ms of speech, a guard against Adam hearing itself. With
echo cancellation off (headset) it now needs the same 96 ms as normal
listening. Synthetic replay: "Stop" caught 11/12 at normal and quiet volume
(unchanged; the miss is the recogniser returning no words for a fast "Stop").
The synthetic words are longer than 256 ms, so only a unit test covers the
short burst. Speakers keep the 256 ms guard. Not yet retested by voice.

## Stop-word detector (2026-12-27)

With the 256 ms guard gone, the user's next run paused on "stop" twice without
the dictation model returning a word. A small keyword spotter (sherpa-onnx
Zipformer 3.3M, 18 MB; its README says Apache-2.0, trained on GigaSpeech) now
listens for "stop" while Adam speaks, on headset output only.

- Alone, synthetic voices: "Stop" 33/36; false fires 7/48 on look-alike
  sentences, nearly all "Store it on the desktop". Stricter thresholds lost far
  more stops.
- Through the real loop: normal and quiet volume 12/12 (was 11/12), barely
  audible 3/6 (was 1/6).
- Not on laptop speakers: not measured against Adam's own echo.
- Not yet retested by voice.

## Milestone 5: wake word and talk key (2026-12-27)

Synthetic voices only; not yet tried with the user's voice.

- "Hey Adam" spotted 43/48 (6 voices, two speeds, two volumes, alone and with
  a question). No false wakes in 60 look-alike phrases ("I had them over",
  "Madam", "Hey Siri"). Real-room false wakes over hours are not measured.
- Wake, replay, transcribe, strip the phrase, sleep again: 12/12 clean
  requests, in one breath and with a pause.
- Ctrl+Alt+A is covered by a unit test; a real key press is not tested.
- 88 tests pass; the model-server test could not run while another Adam held
  port 8137.

## Milestone 6a: actions and notes (2026-12-27)

Real model (Qwen3.5 4B) through the real reply code; apps and keys faked,
temporary database. Not tried by voice.

- Tool choice alone: 20/20 spoken-style requests (tool call in 0.2-1.0 s).
- A 20-turn conversation found two wrong actions: "Open photoshop" opened the
  previous app, and "Set a timer" invented one hour. Both are now checked in
  code against the user's words; the rerun was correct.
- A timer rang in the real app. The listed apps are installed. Real app
  launching and media/volume key presses were not exercised.
