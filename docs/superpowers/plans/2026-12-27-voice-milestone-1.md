# Adam voice, milestone 1 (baseline and skeleton) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Download the approved models with verification, run each stage alone on this laptop, and report measured per-stage latency and memory.

**Architecture:** A Python package in `voice/` with a manifest-driven downloader, one thin wrapper per stage behind the design's interfaces, and a `bench` command. Later milestones connect the wrappers.

**Tech Stack:** Python 3.12 venv, sherpa-onnx, onnxruntime, kokoro-onnx, llama.cpp `llama-server` (CUDA), numpy, pytest.

**Spec:** `docs/design.md` (approved 2026-12-27, including GPL espeak phonemizer, Nemotron STT and the five tools). Execution: native, in this session.

## Global Constraints

- No cloud APIs, telemetry or cloud fallback. Servers bind 127.0.0.1 only.
- Run time sets `HF_HUB_OFFLINE=1`; only `adam_voice.setup` downloads.
- Every asset has an exact size. SHA-256 comes from the publisher; where none is published it is recorded `unverified`, never self-computed into the manifest.
- Models in `voice/models/` (gitignored). Audio inside the pipeline is 16 kHz mono float32.
- LLM thinking is off.

## Review Focus

- Interrupted or corrupted download: never activated; rerun recovers. (Task 1)
- Missing model at run time: one clear message naming `python -m adam_voice.setup`. (Task 2)
- Something else already on the LLM port: refuse, never talk to an unknown server. (Task 3)
- GPU not used (llama.cpp falls back to CPU): reported loudly, not silently measured. (Task 3)
- Reasoning text leaking into replies: must never reach speech. (Task 3)

---

### Task 1: Package, manifest and verified downloader

**Files:** Create `voice/pyproject.toml`, `voice/adam_voice/{__init__,assets,setup}.py`, `voice/assets.toml`, `voice/tests/test_assets.py`; modify `.gitignore`.

**Interfaces — Produces:** `Asset(name: str, url: str, size: int, sha256: str | None, dest: str, unpack: bool=False)`; `load_manifest(path: Path) -> list[Asset]`; `ensure(asset, root: Path, open_url=urlopen) -> Path`; `AssetError`.

- [ ] Tests: `test_verified_download_is_activated`, `test_wrong_hash_is_not_activated` (raises `AssetError`, no file at dest), `test_short_download_is_not_activated`, `test_existing_good_file_is_not_downloaded_again`, `test_corrupt_existing_file_is_replaced`, `test_zip_path_traversal_rejected`. Run, see them fail.
- [ ] Implement: stream to `<dest>.partial`, check size then hash, `os.replace`. Run, pass.
- [ ] Generate `assets.toml` from the publishers' APIs (llama.cpp b13723 CUDA 13.5 + cudart; `unsloth/Qwen3.5-4B-GGUF` Q4_K_M; Nemotron 560 ms int8 with its test wavs; Smart Turn v3.2 cpu; sherpa-onnx `silero_vad.onnx`; kokoro-onnx `model-files-v1.0`), URLs pinned to revisions. Run `python -m adam_voice.setup`; expect every asset `ok`. Commit.

### Task 2: Config, timeline and audio stages

**Files:** Create `voice/config.toml`, `voice/adam_voice/{config,timeline,audio}.py`, `voice/adam_voice/stages/{__init__,vad,turn,stt,tts}.py`, `voice/adam_voice/stages/_whisper_features.py` (copied from Pipecat, BSD-2, header kept), `voice/tests/{test_timeline,test_config,test_stages}.py`.

**Interfaces — Produces:** `load_config(path) -> Config`; `Config.require(*relative_paths) -> None` raises `MissingModel`; `Timeline(clock=time.perf_counter).mark(name)`, `.spans() -> dict[str, float]` in ms; `read_wav(path) -> np.ndarray`; `SileroVad(model).feed(frame: float32[512]) -> float`, `.reset()`; `SmartTurn(model).probability(audio) -> float`; `NemotronStt(dir).start()`, `.feed(frame) -> str`, `.finish() -> str`; `KokoroTts(model, voices, voice).synthesize(text) -> tuple[np.ndarray, int]`.

- [ ] Unit tests: `test_spans_are_between_consecutive_marks`, `test_missing_model_names_setup_command`, `test_read_wav_resamples_to_16k_mono`. Fail, implement, pass.
- [ ] Model tests (skip if models absent): VAD of 1 s zeros < 0.1 and of the speech wav > 0.5 on some frame; SmartTurn returns 0..1; STT on `test_wavs/0.wav` returns non-empty text; TTS returns > 0.5 s of audio and STT of it contains "seven". Fail, implement, pass. Commit.

### Task 3: LLM server wrapper

**Files:** Create `voice/adam_voice/stages/llm.py`, `voice/tests/test_llm.py`.

**Interfaces — Produces:** `LlamaServer(exe, model, port, ctx=8192).start(timeout=120)`, `.stop()`, `.gpu_layers -> str`; `stream(messages: list[dict]) -> Iterator[str]`; `parse_sse(lines) -> Iterator[str]`.

- [ ] Tests: `test_parse_sse_yields_content_only` (ignores `reasoning_content`, `[DONE]`, blanks), `test_start_refuses_busy_port`. Fail, implement, pass.
- [ ] Implement: `llama-server --host 127.0.0.1`, `-ngl 99`, request with `chat_template_kwargs={"enable_thinking": false}`, `cache_prompt`, no web UI; read the offload line from the server log.
- [ ] Model test: a one-word question streams a non-empty answer with no `<think>`. Commit.

### Task 4: Benchmark and report

**Files:** Create `voice/adam_voice/bench.py`, `docs/measurements.md`.

**Interfaces — Consumes:** every stage above.

- [ ] Run each stage 10 times with all models loaded together; report p50/p95 for VAD per frame, Smart Turn, STT per chunk and finalise, LLM first token and first clause, TTS first clause; GPU and RAM use; an estimated end-of-speech-to-first-audio sum with the 200 ms VAD wait.
- [ ] Write the numbers to `docs/measurements.md`, marked as file-based (no microphone or speaker). State the old Android pipeline's baseline as code-derived only. Commit.
