"""Run conversations against the real model with a simulated phone and laptop.

    python tests/evaluate.py [conversations/context.jsonl ...] [--show]

Every turn is checked: exactly the effects listed must happen, and nothing else. A turn is
[words, [effect patterns], reply pattern or "", {"ago": minutes of silence before it}].
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from adam_voice.capabilities import Context, load  # noqa: E402
from adam_voice.config import load_config  # noqa: E402
from adam_voice.__main__ import place_services  # noqa: E402
from adam_voice.contacts import Contacts  # noqa: E402
from adam_voice.link.brain import Brain  # noqa: E402
from adam_voice.stages.llm import LlamaServer  # noqa: E402
from adam_voice.state import State  # noqa: E402
from adam_voice.store import Store  # noqa: E402

PEOPLE = [{"name": n, "number": f"+91980000000{i}"} for i, n in enumerate(
    ["Priya Sharma", "Rahul Das", "Rahul Sen", "Dipika Rao", "Mum", "Arjun Nair"])]
ACTIONS = {"open_app", "open_link", "media", "call", "find_contact", "whatsapp", "clock",
           "play_search"}


class Media:
    def now(self):
        return None

    def send(self, command, seconds=0):
        return True


class Speaker:
    def muted(self):
        return False

    def set(self, muted):
        pass


def effect(order: dict) -> str:
    action = order["action"]
    parts = {"open_app": ("open", order.get("name")),
             "whatsapp": ("whatsapp", order.get("name"), order.get("text")),
             "call": ("call", order.get("name")),
             "media": ("media", order.get("command"), order.get("seconds") or None),
             "play_search": ("play", order.get("text")),
             "open_link": ("link", order.get("name"), unquote(order.get("url") or "")),
             "clock": ("clock", order.get("command"), order.get("hour"), order.get("minute"),
                       order.get("seconds"))}[action]
    return ":".join(str(p) for p in parts if p is not None).lower()


def run(talk: dict, model, folder: Path) -> list[dict]:
    """One result per turn."""
    done, late = [], [0.0]
    contacts = Contacts(None)
    contacts.update("phone", PEOPLE)
    config = load_config(ROOT / "config.toml")
    context = Context(
        Store(folder / f"{talk['n']}.db"), apps=config["apps"],
        start=lambda url: done.append(f"laptop:{unquote(str(url))}".lower()),
        run=lambda args: done.append(f"laptop:{' '.join(map(str, args))}".lower()),
        press=lambda key: done.append(f"laptop:key {key}"), media=Media(), speaker=Speaker(),
        windows=lambda: [], tabs=lambda w: [], focus=lambda w: False, processes=lambda: [],
        installed=lambda: [], timeout=0.0, contacts=contacts,
        state=State(None, now=lambda: time.time() + late[0]), **place_services())
    box = load(context)

    def perform(order):
        if order["action"] == "find_contact":
            found = contacts.match(order["name"])
            if len(found) > 1:
                return {"status": "ambiguous", "options": found}
            return {"status": "found", "label": found[0]} if found else {"status": "missing"}
        done.append(effect(order))
        return {"status": {"call": "calling", "clock": "sent"}.get(order["action"], "opened"),
                "label": order.get("name")}

    brain = Brain(lambda m: model.stream(m, max_tokens=300, tools=box.specs()), context, box,
                  words=lambda m: model.stream(m, max_tokens=300))
    results = []
    for turn in talk["t"]:
        words, wanted = turn[0], turn[1]
        pattern = turn[2] if len(turn) > 2 else ""
        options = turn[3] if len(turn) > 3 else {}
        late[0] += 60 * options.get("ago", 0)
        if talking := brain._talks.get(talk["n"]):  # a yes expires by its own clock
            talking.pending_until -= 60 * options.get("ago", 0)
        done.clear()
        reply, _ = brain.say(talk["n"], words, None, ACTIONS, perform)
        acted = len(done) == len(wanted) and all(
            re.fullmatch(w, d, re.DOTALL) for w, d in zip(wanted, done))
        said = not pattern or re.search(pattern, reply, re.IGNORECASE)
        if acted and said:
            kind = "ok"
        elif done and not acted:
            kind = "wrong action"
        elif wanted and not done:
            kind = "asked" if reply.rstrip().endswith("?") else "did nothing"
        else:
            kind = "reply"
        results.append({"words": words, "kind": kind, "did": list(done), "reply": reply,
                        "wanted": wanted, "pattern": pattern})
    return results


def main(argv: list[str]) -> int:
    show = "--show" in argv
    here = Path(__file__).parent
    files = [Path(a) for a in argv if not a.startswith("--")] or [
        here / "conversations" / "context.jsonl"]
    talks = [json.loads(line) for f in files for line in f.read_text("utf-8").splitlines()
             if line.strip()]
    config = load_config(ROOT / "config.toml")
    exe, weights = config.require(config["llm"]["server"], config["llm"]["model"])
    model = LlamaServer(exe, weights, config["llm"]["port"],
                        Path(tempfile.gettempdir()) / "adam-eval.log", config["llm"]["context"])
    model.start()
    counts, whole = {}, 0
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            for talk in talks:
                results = run(talk, model, Path(folder))
                whole += all(r["kind"] == "ok" for r in results)
                for i, r in enumerate(results, 1):
                    counts[r["kind"]] = counts.get(r["kind"], 0) + 1
                    if r["kind"] != "ok" or show:
                        print(f"{talk['n']}#{i} [{r['kind']}] {r['words']!r}\n"
                              f"    did {r['did']} said {r['reply']!r}\n"
                              f"    wanted {r['wanted']} {r['pattern']!r}", flush=True)
    finally:
        model.stop()
    turns = sum(counts.values())
    print(f"\n{counts.get('ok', 0)}/{turns} turns right; {whole}/{len(talks)} conversations "
          f"right all through; {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
