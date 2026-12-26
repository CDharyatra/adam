"""`python -m adam_voice.bench`: time every stage with all models loaded.

File-based: no microphone or speaker is involved.
"""

from __future__ import annotations

import statistics
import subprocess
import tempfile
import time
from pathlib import Path

import psutil

from .audio import read_wav
from .config import load_config
from .setup import ROOT
from .stages.llm import LlamaServer
from .stages.stt import NemotronStt
from .stages.tts import KokoroTts
from .stages.turn import SmartTurn
from .stages.vad import FRAME, SileroVad

RUNS = 10
VAD_SILENCE_MS = 200
SYSTEM = ("You are Adam, a voice assistant. Answer in one or two short spoken sentences. "
          "No lists, no markdown.")
QUESTIONS = [
    "What is the capital of Japan?", "Why is the sky blue?", "How do I boil an egg?",
    "What should I cook tonight?", "Can you explain what a battery does?",
    "Who wrote Romeo and Juliet?", "How far away is the moon?", "Give me a tip to sleep better.",
    "What is twelve times seven?", "Why do cats purr?",
]


def ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000


def first_clause(deltas) -> str:
    """Text up to the first punctuation mark after at least three words."""
    text = ""
    for delta in deltas:
        text += delta
        if len(text.split()) >= 3 and any(mark in delta for mark in ",.!?;:"):
            break
    return text.strip()


def gpu_used_mib() -> int:
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True)
    return int(out.split()[0])


def row(name: str, values: list[float]) -> str:
    ordered = sorted(values)
    p95 = ordered[min(len(ordered) - 1, round(0.95 * len(ordered)) - 1)]
    return f"| {name} | {statistics.median(ordered):.1f} | {p95:.1f} |"


def main() -> None:
    config = load_config(ROOT / "config.toml")
    llm_cfg, tts_cfg = config["llm"], config["tts"]
    exe, llm_model = config.require(llm_cfg["server"], llm_cfg["model"])
    stt_dir, vad_model, turn_model, tts_model, voices = config.require(
        config["stt"]["dir"], config["vad"]["model"], config["turn"]["model"],
        tts_cfg["model"], tts_cfg["voices"])

    gpu_before = gpu_used_mib()
    server = LlamaServer(exe, llm_model, llm_cfg["port"],
                         Path(tempfile.gettempdir()) / "adam-llama.log", llm_cfg["context"])
    load_start = time.perf_counter()
    server.start()
    try:
        vad, turn = SileroVad(vad_model), SmartTurn(turn_model)
        stt = NemotronStt(stt_dir, config["stt"]["threads"])
        tts = KokoroTts(tts_model, voices, tts_cfg["voice"])
        load_s = ms(load_start) / 1000
        speech = read_wav(stt_dir / "test_wavs" / "0.wav")
        frames = [speech[i:i + FRAME] for i in range(0, len(speech) - FRAME + 1, FRAME)]

        # Warm up once so first-call setup is not counted.
        tts.synthesize("Ready.")
        "".join(server.stream([{"role": "system", "content": SYSTEM},
                               {"role": "user", "content": "Hello."}], max_tokens=16))

        results: dict[str, list[float]] = {k: [] for k in (
            "VAD, one 32 ms frame", "Smart Turn", "STT, work per second of audio",
            "STT finalise", "LLM first token", "LLM first clause", "TTS first clause",
            "Estimated: end of speech to first audio")}
        heard = clause = ""
        for question in QUESTIONS[:RUNS]:
            vad.reset()
            t = time.perf_counter()
            for frame in frames:
                vad.feed(frame)
            results["VAD, one 32 ms frame"].append(ms(t) / len(frames))

            t = time.perf_counter()
            turn.probability(speech)
            turn_ms = ms(t)

            stt.start()
            t = time.perf_counter()
            for frame in frames:
                stt.feed(frame)
            results["STT, work per second of audio"].append(ms(t) / (len(speech) / 16000))
            t = time.perf_counter()
            heard = stt.finish()
            stt_ms = ms(t)

            messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
            t = time.perf_counter()
            token_ms: list[float] = []

            def timed():
                for delta in server.stream(messages, max_tokens=80):
                    token_ms.append(ms(t))
                    yield delta

            stream = timed()
            clause = first_clause(stream)
            llm_ms = ms(t)
            stream.close()

            t = time.perf_counter()
            tts.synthesize(clause)
            tts_ms = ms(t)

            results["Smart Turn"].append(turn_ms)
            results["STT finalise"].append(stt_ms)
            results["LLM first token"].append(token_ms[0])
            results["LLM first clause"].append(llm_ms)
            results["TTS first clause"].append(tts_ms)
            results["Estimated: end of speech to first audio"].append(
                VAD_SILENCE_MS + turn_ms + stt_ms + llm_ms + tts_ms)

        done, total = server.gpu_layers
        print(f"Load time: {load_s:.1f} s. GPU layers: {done}/{total}"
              + ("" if done == total else "  <-- WARNING: LLM is partly on the CPU"))
        print(f"GPU memory: {gpu_used_mib()} MiB used ({gpu_before} MiB before loading)")
        print(f"RAM: speech stages {psutil.Process().memory_info().rss / 2**30:.2f} GiB, "
              f"llama-server {psutil.Process(server._process.pid).memory_info().rss / 2**30:.2f} GiB")
        print(f"Last transcript: {heard}\nLast first clause: {clause}\n")
        print("| Stage (ms) | p50 | p95 |\n|---|---|---|")
        for name, values in results.items():
            print(row(name, values))
        print(f"\n(The estimate includes a fixed {VAD_SILENCE_MS} ms VAD silence wait.)")
    finally:
        server.stop()


if __name__ == "__main__":
    main()
