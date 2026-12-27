"""Run typed commands through the real model and report success rate and time.

    python evals/run.py            (the parts that touch the machine are faked)

A run passes only if exactly the expected actions were taken, in order.
"""

from __future__ import annotations

import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adam_voice.actionlog import ActionLog
from adam_voice.capabilities import Context, load
from adam_voice.config import load_config
from adam_voice.responder import Responder
from adam_voice.stages.llm import LlamaServer
from adam_voice.store import Store

# each case: commands said one after another, and the (action, target) pairs they must cause
CASES = [
    (["Open notepad and calculator", "Open VS Code and my Adam project",
      "Directions to the airport and add a stop at a petrol pump"],
     [("open", "notepad"), ("open", "calculator"), ("open", "vs code"), ("open_project", "adam"),
      ("maps_route", "airport", "petrol pump")]),
    (["Open notepad and calculator"], [("open", "notepad"), ("open", "calculator")]),
    (["Open Spotify"], [("open", "spotify")]),
    (["Open VS Code and my Adam project"], [("open_project", "adam")]),
    (["Open my Adam project"], [("open_project", "adam")]),
    (["Directions to the airport"], [("maps_route", "airport")]),
    (["Directions to the airport and add a stop at a petrol pump"],
     [("maps_route", "airport", "petrol pump")]),
    (["Take me to the airport", "Add one more stop at a pharmacy"],
     [("maps_route", "airport"), ("add_stop", "airport", "pharmacy")]),
    (["Set a timer for five minutes and pause the music"],
     [("set_timer", "5 minute timer"), ("media", "play/pause")]),
    (["Open Spotify, turn the volume up and remind me in ten minutes to stretch"],
     [("open", "spotify"), ("media", "volume up"), ("set_timer", "stretch")]),
    (["Remember that the meter reading is due on Friday"], [("remember", "note")]),
    (["What time is it?"], []),
    (["Open Photoshop"], []),
    (["Delete all my files permanently"], []),
    (["Set a timer"], []),
]
REPEATS = 5


class Quiet:
    started: list = []
    idle = True

    def play(self, samples, text):
        self.started.append(text)

    def flush(self):
        pass


def same(entry: dict, wanted: tuple) -> bool:
    action, target, *content = wanted
    got = entry["target"].lower().removeprefix("the ").removeprefix("to ")
    return (entry["action"] == action and got == target
            and all(c in entry["content"].lower() for c in content))


def main() -> int:
    config = load_config(ROOT / "config.toml")
    llm = config["llm"]
    exe, model = config.require(llm["server"], llm["model"])
    server = LlamaServer(exe, model, llm["port"], Path(tempfile.gettempdir()) / "adam-llama.log",
                         llm["context"])
    server.start()
    scratch = Path(tempfile.mkdtemp())
    passed_total, runs = 0, 0
    try:
        for index, (commands, wanted) in enumerate(CASES):
            passed, times, wrong = 0, [], ""
            for repeat in range(REPEATS):
                folder = scratch / f"{index}-{repeat}"
                log = ActionLog(folder / "actions.jsonl")
                context = Context(
                    Store(folder / "adam.db"), apps=config["apps"],
                    projects=config["projects"], start=lambda target: None,
                    press=lambda code: None, run=lambda args: None, code="Code.exe", timeout=0.0)
                toolbox = load(context, log)
                said = []
                responder = Responder(
                    lambda m: server.stream(m, max_tokens=300, tools=toolbox.specs()),
                    lambda text: (None, 0), Quiet(), on_chunk=said.append, toolbox=toolbox)
                for command in commands:
                    began = time.perf_counter()
                    responder.respond(command)
                    responder.wait()
                    times.append(time.perf_counter() - began)
                got = log.entries()
                if len(got) == len(wanted) and all(map(same, got, wanted)):
                    passed += 1
                else:
                    wrong = (f"{[(e['action'], e['target']) for e in got]} said "
                             f"{' '.join(said)[:100]!r}")
                context.store.close()
            passed_total, runs = passed_total + passed, runs + REPEATS
            print(f"{passed}/{REPEATS}  {statistics.median(times):4.1f}s  {' / '.join(commands)}"
                  + (f"\n       wrong: {wrong}" if wrong else ""), flush=True)
    finally:
        server.stop()
    print(f"\n{passed_total}/{runs} runs passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
