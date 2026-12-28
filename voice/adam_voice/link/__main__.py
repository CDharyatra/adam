"""The laptop side of the phone app.

    python -m adam_voice.link             serve paired phones (leave it running)
    python -m adam_voice.link pair        show a QR code to pair a phone
    python -m adam_voice.link devices     list paired phones
    python -m adam_voice.link revoke NAME remove one
"""

from __future__ import annotations

import argparse
import json
import socket
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

import segno

from ..config import MissingModel, load_config
from ..contacts import Contacts
from ..setup import ROOT
from .certs import certificate
from .devices import Devices
from .server import LinkServer, private, wifi_address

PORT, DISCOVERY_PORT = 8443, 8444
DATA = ROOT / "data"


def answer_searches(host: str, reply: bytes) -> None:
    """A phone looking for the laptop broadcasts "ADAM?1"; answer it, locally only."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("", DISCOVERY_PORT))
        while True:
            message, sender = s.recvfrom(64)
            if message == b"ADAM?1" and private(sender[0]):
                s.sendto(reply, sender)


def aloud(tts, words: str) -> None:
    """Say something on the laptop's own speakers."""
    from ..speaker import Speaker

    print(f"  {words}")
    if tts:
        try:
            samples, _ = tts.synthesize(words)
            with Speaker() as player:
                player.play(samples, words)
                while not player.idle:
                    time.sleep(0.05)
        except Exception as e:  # it was printed; a missing speaker must not stop the server
            print(f"  could not say it: {e}")


def serve(host: str | None = None) -> int:
    from .. import windows
    from ..actionlog import ActionLog, ConversationLog
    from ..capabilities import Context, load
    from ..state import State
    from ..handover import Floor, Heartbeat, SharedHistory, ring
    from ..listen import build_listener
    from ..stages.tts import KokoroTts
    from .voice import VoiceSession
    from ..__main__ import place_services
    from ..stages.llm import LlamaServer, LlmError
    from ..store import Store
    from .brain import Brain

    host = host or wifi_address()
    if not host:
        print("This laptop is not on a local network.")
        return 1
    config = load_config(ROOT / "config.toml")
    llm = config["llm"]
    try:
        exe, model = config.require(llm["server"], llm["model"])
        print("Loading...", flush=True)
        model_server = LlamaServer(exe, model, llm["port"],
                                   Path(tempfile.gettempdir()) / "adam-llama.log", llm["context"])
        model_server.start()
    except (MissingModel, LlmError) as e:
        print(e)
        return 1
    services = place_services()
    context = Context(Store(DATA / "adam.db"), apps=config["apps"],
                      projects=config.sections.get("projects", {}), code=windows.vscode(),
                      unsupported=ConversationLog(DATA / "unsupported.jsonl").missed,
                      state=State(DATA / "context.bin"),
                      contacts=Contacts(DATA / "contacts.bin"),
                      **services)
    toolbox = load(context, ActionLog(DATA / "actions.jsonl"))
    index = services["places"]
    brain = Brain(lambda m: model_server.stream(m, max_tokens=300, tools=toolbox.specs()), context,
                  toolbox, lambda: [r[0] for r in index.regions()] if index else [],
                  record=ConversationLog(DATA / "conversations.jsonl").add,
                  shared=SharedHistory(DATA / "history.json"),
                  words=lambda m: model_server.stream(m, max_tokens=300))
    cert, key, fingerprint = certificate(DATA)
    voice = tts = None
    floor = Floor(DATA / "floor.json")
    try:
        speech = config["tts"]
        tts = KokoroTts(*config.require(speech["model"], speech["voices"]), speech["voice"])
        listener = build_listener(config)
        tts.synthesize("Ready.")  # the first use is slow
        "".join(model_server.stream([{"role": "user", "content": "Hi"}], max_tokens=1))
        times = ConversationLog(DATA / "voice_timings.jsonl")

        def voice(talk, send, send_audio):
            return VoiceSession(talk, listener, tts.synthesize, send, send_audio, floor, times.add)
    except MissingModel as e:
        print(f"Phones can type but not talk: {e}")
    link = LinkServer(Devices(DATA / "devices.json"), brain, cert, key, host, PORT, voice,
                      context.contacts)
    link.start()
    found = json.dumps({"port": link.port, "cert": fingerprint}).encode()
    threading.Thread(target=answer_searches, args=(host, found), daemon=True).start()
    print(f"Adam is ready for your paired phones at {host}:{link.port}. Ctrl+C to stop.")
    try:
        laptop = Heartbeat(DATA / "laptop_voice.json")
        while True:
            time.sleep(1)
            ring(context.store, laptop, floor, lambda words: aloud(tts, words), datetime.now())
    except KeyboardInterrupt:
        print()
    finally:
        link.close()
        model_server.stop()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", default="serve",
                        choices=("serve", "pair", "devices", "revoke"))
    parser.add_argument("name", nargs="?")
    parser.add_argument("--host", help="listen on this address instead of the Wi-Fi one")
    args = parser.parse_args(argv)
    devices = Devices(DATA / "devices.json")
    if args.command == "serve":
        return serve(args.host)
    if args.command == "devices":
        for device, name, paired in devices.all():
            print(f"{name}  (paired {paired}, id {device})")
        return 0
    if args.command == "revoke":
        if not args.name:
            parser.error("name the phone to remove")
        gone = [i for i, name, _ in devices.all() if args.name in (i, name)]
        for device in gone:
            Contacts(DATA / "contacts.bin").drop(device)
        print("Removed." if devices.revoke(args.name) else "No phone by that name.")
        return 0
    host = wifi_address()
    if not host:
        print("This laptop is not on a local network.")
        return 1
    _, _, fingerprint = certificate(DATA)
    code = {"adam": 1, "host": host, "port": PORT, "cert": fingerprint, "code": devices.new_code()}
    print("Scan this with the Adam app. It works once, for 10 minutes.\n")
    segno.make(json.dumps(code, separators=(",", ":")), error="m").terminal(compact=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
