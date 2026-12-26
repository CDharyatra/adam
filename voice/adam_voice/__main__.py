"""`python -m adam_voice`: talk to Adam. Ctrl+C to stop."""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from .config import MissingModel, load_config
from .listen import Final, build_listener, show
from .mic import MicError, Microphone
from .responder import Responder
from .setup import ROOT
from .speaker import SilentPlayer, Speaker
from .stages.llm import LlamaServer, LlmError
from .stages.tts import KokoroTts

TAIL_FRAMES = 10  # about 0.3 s after playback, so Adam does not hear its own tail


def converse(frames, listener, responder, on_event, on_reply_done) -> None:
    """Half-duplex loop: the microphone is ignored while Adam speaks."""
    tail, speaking = 0, False
    for frame in frames:
        if speaking:
            if responder.busy:
                tail = TAIL_FRAMES
                continue
            if tail > 0:
                tail -= 1
                if tail:
                    continue
                listener.reset()
                speaking = False
                on_reply_done()
                continue
        if event := listener.feed(frame):
            on_event(event)
            if isinstance(event, Final):
                responder.respond(event.text)
                speaking, tail = True, TAIL_FRAMES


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
                converse(mic, listener, responder, show,
                         lambda: print(timing(responder.marks, listener.last_speech,
                                              "you stopped")))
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
