"""`python -m adam_voice`: talk to Adam. Ctrl+C to stop."""

from __future__ import annotations

import argparse
import msvcrt
import tempfile
from collections import deque
from datetime import datetime
from pathlib import Path

import numpy as np

from . import windows
from .actionlog import ActionLog, ConversationLog
from .capabilities import Context, load
from .config import MissingModel, load_config
from .conversation import converse
from .handover import Floor, Heartbeat, SharedHistory
from .echo import EchoCanceller, needs_echo_cancel
from .keys import Hotkey
from .listen import build_listener, show
from .mic import MicError, Microphone
from .places.index import PlaceIndex
from .places.route import load_router
from .places.saved import SavedPlaces
from .responder import Responder
from .setup import ROOT
from .speaker import SilentPlayer, Speaker
from .store import Store
from .stages.kws import KeywordSpotter
from .stages.llm import LlamaServer, LlmError
from .stages.tts import KokoroTts
from .state import State
from .contacts import Contacts

RAW_FRAMES = 70  # about 2 s of unprocessed microphone, for a missed "stop"


def place_services() -> dict:
    """The map index, road times and saved places, as far as they exist."""
    folder = ROOT / "data" / "places"
    index = PlaceIndex(folder / "places.db")
    return {"places": index if index.regions() else None, "router": load_router(folder),
            "saved": SavedPlaces(ROOT / "data" / "saved.json")}


def enter_pressed() -> bool:
    pressed = False
    while msvcrt.kbhit():
        pressed = msvcrt.getwch() in "\r " or pressed
    return pressed


def beep(rate: int = 24000) -> np.ndarray:
    """A short soft tone: Adam is awake."""
    t = np.arange(int(0.12 * rate)) / rate
    return (0.15 * np.sin(2 * np.pi * 880 * t) * np.hanning(len(t))).astype(np.float32)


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
    parser.add_argument("--no-wake", action="store_true",
                        help="always listen, without waiting for \"Hey Adam\"")
    parser.add_argument("--debug", action="store_true",
                        help="show what is picked up while Adam speaks")
    parser.add_argument("--log", action="store_true", help="show the actions Adam has taken")
    args = parser.parse_args(argv)
    action_log = ActionLog(ROOT / "data" / "actions.jsonl")
    if args.log:
        for e in action_log.entries():
            print(f"{e['time']}  {e['device']}  {e['action']}: {e['target']}  [{e['result']}]"
                  + (f"  {e['content']}" if e["content"] else ""))
        return 0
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

        store = Store(ROOT / "data" / "adam.db")
        context = Context(store, apps=config["apps"], projects=config.sections.get("projects", {}),
                          code=windows.vscode(), state=State(ROOT / "data" / "context.bin"),
                          contacts=Contacts(ROOT / "data" / "contacts.bin"),
                          unsupported=ConversationLog(ROOT / "data" / "unsupported.jsonl").missed,
                          **place_services())
        toolbox = load(context, action_log)
        talk_log = ConversationLog(ROOT / "data" / "conversations.jsonl")
        with SilentPlayer() if args.mute else Speaker() as player:
            responder = Responder(
                lambda m: server.stream(m, max_tokens=300, tools=toolbox.specs()), tts.synthesize,
                player, on_chunk=lambda text: print(f"  ADAM: {text}"), toolbox=toolbox,
                shared=SharedHistory(ROOT / "data" / "history.json"),
                words=lambda m: server.stream(m, max_tokens=300), contacts=context.contacts,
                record=lambda turn: talk_log.add({"device": "laptop", **turn}),
                state=context.state, prepare=lambda words: setattr(context.request, "words", words))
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
                wake_cfg = config["wake"]
                talk_key = Hotkey(wake_cfg["hotkey"])
                wake = None
                if not args.no_wake:
                    wake = KeywordSpotter(config.require(config["kws"]["dir"])[0],
                                          ROOT / "keywords_wake.txt")

                def on_wake():
                    print("  (awake)")
                    player.play(beep(), "")

                def key_pressed():
                    typed, combo = enter_pressed(), talk_key.pressed()
                    return typed or combo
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
                        spotter = KeywordSpotter(config.require(config["kws"]["dir"])[0],
                                              ROOT / "keywords_stop.txt")
                floor = Floor(ROOT / "data" / "floor.json")
                beat = Heartbeat(ROOT / "data" / "laptop_voice.json")

                def due() -> list[str]:
                    beat.beat()
                    return store.due(datetime.now())
                if wake:
                    print(f"Asleep. Say \"Hey Adam\" or press {wake_cfg['hotkey']}.")
                converse(frames, listener, responder, player, show,
                         lambda at: print(timing(responder.marks, at, "you stopped")),
                         barge=not (args.no_barge or args.mute),
                         spotter=spotter,
                         recheck=lambda: listener.transcribe(np.concatenate(recent)),
                         key_pressed=key_pressed, wake=wake, on_wake=on_wake,
                         alerts=due,
                         muted=lambda: floor.held_by_other("laptop"),
                         on_sleep=lambda: print("  (asleep)"),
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
