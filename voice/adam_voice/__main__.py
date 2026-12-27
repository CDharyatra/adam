"""`python -m adam_voice`: talk to Adam. Ctrl+C to stop."""

from __future__ import annotations

import argparse
import msvcrt
import tempfile
from collections import deque
from pathlib import Path

import numpy as np

from .config import MissingModel, load_config
from .conversation import converse
from .echo import EchoCanceller, needs_echo_cancel
from .listen import build_listener, show
from .mic import MicError, Microphone
from .responder import Responder
from .setup import ROOT
from .speaker import SilentPlayer, Speaker
from .stages.kws import StopSpotter
from .stages.llm import LlamaServer, LlmError
from .stages.tts import KokoroTts

RAW_FRAMES = 70  # about 2 s of unprocessed microphone, for a missed "stop"


def enter_pressed() -> bool:
    pressed = False
    while msvcrt.kbhit():
        pressed = msvcrt.getwch() in "\r " or pressed
    return pressed


def keeping(frames, recent: deque):
    for frame in frames:
        recent.append(frame)
        yield frame


def timing(marks: dict, start: float, label: str) -> str:
    if "first_audio" not in marks:
        return ""
    return (f"       (first token {(marks['first_token'] - start) * 1000:.0f} ms, first audio "
            f"{(marks['first_audio'] - start) * 1000:.0f} ms after {label})"
            if "first_token" in marks else "")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", action="append", help="say this instead of using the microphone")
    parser.add_argument("--mute", action="store_true", help="do not play audio")
    parser.add_argument("--device", type=int, help="input device number")
    parser.add_argument("--no-barge", action="store_true",
                        help="ignore the microphone while Adam speaks")
    parser.add_argument("--echo", choices=("auto", "on", "off"), default="auto",
                        help="echo cancellation (auto: off when the output is a headset)")
    parser.add_argument("--debug", action="store_true",
                        help="show what is picked up while Adam speaks")
    args = parser.parse_args(argv)
    server = None
    try:
        config = load_config(ROOT / "config.toml")
        llm, tts_cfg = config["llm"], config["tts"]
        exe, model = config.require(llm["server"], llm["model"])
        voice_model, voices = config.require(tts_cfg["model"], tts_cfg["voices"])
        print("Loading...", flush=True)
        server = LlamaServer(exe, model, llm["port"],
                             Path(tempfile.gettempdir()) / "adam-llama.log", llm["context"])
        server.start()
        done, total = server.gpu_layers
        if done != total:
            print(f"warning: only {done}/{total} model layers are on the GPU; replies will be slow")
        tts = KokoroTts(voice_model, voices, tts_cfg["voice"])
        listener = None if args.text else build_listener(config)
        # Warm up both so the first reply is not slowed by first-use setup.
        tts.synthesize("Ready.")
        "".join(server.stream([{"role": "user", "content": "Hi"}], max_tokens=1))

        with SilentPlayer() if args.mute else Speaker() as player:
            responder = Responder(lambda m: server.stream(m, max_tokens=200), tts.synthesize,
                                  player, on_chunk=lambda text: print(f"  ADAM: {text}"))
            if args.text:
                for text in args.text:
                    print(f"  YOU: {text}")
                    responder.respond(text)
                    start = responder.marks.get("start")
                    responder.wait()
                    print(timing(responder.marks, start, "the request"))
                return 0
            with Microphone(args.device) as mic:
                print(f"Listening on: {mic.name}. Ctrl+C to stop. Nothing is saved.")
                print("Press Enter or Space to cut Adam off.")
                recent = deque(maxlen=RAW_FRAMES)
                spotter = None
                frames = keeping(mic, recent)
                if not args.mute:
                    cancel = needs_echo_cancel(args.echo, player.name)
                    print(f"Speaking on: {player.name}. "
                          f"Echo cancellation {'on' if cancel else 'off'}.")
                    if cancel:
                        canceller = EchoCanceller()
                        player.tap = canceller.reference
                        frames = map(canceller.clean, frames)
                    elif listener:
                        listener.no_echo()
                        spotter = StopSpotter(config.require(config["kws"]["dir"])[0],
                                              ROOT / "keywords_stop.txt")
                converse(frames, listener, responder, player, show,
                         lambda at: print(timing(responder.marks, at, "you stopped")),
                         barge=not (args.no_barge or args.mute),
                         spotter=spotter,
                         recheck=lambda: listener.transcribe(np.concatenate(recent)),
                         key_pressed=enter_pressed,
                         note=(lambda text: print(f"  [mic] {text}")) if args.debug else None)
    except KeyboardInterrupt:
        print()
    except (MicError, MissingModel, LlmError) as e:
        print(e)
        return 1
    finally:
        if server:
            server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
