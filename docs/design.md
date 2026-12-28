# Adam agent: design (Phase 2, awaiting approval)

> **Out of date for Spotify:** no Web API or SDK is used (see capabilities.md).

Date: 2026-12-27. Background: [capability-matrix.md](capability-matrix.md),
[research.md](research.md). The voice layer's design is in
[design-voice.md](design-voice.md). **Not built yet** unless marked "exists".

## Three architectures

| | A. Our own core with plug-ins **(recommended)** | B. General UI agent (UFO / mobile-use style) | C. Home Assistant as the hub |
|---|---|---|---|
| How it acts | A tested recipe per action; model picks and fills in | Model reads the screen and clicks | Intents and integrations; custom ones for apps |
| Reliability with a 4B model | Highest | Low: many decisions per task | Good for its own intents |
| New app | New plug-in file | Nothing to write, but unpredictable | New integration |
| Phone | Our Android app | Their portal app | Their companion app |
| Windows apps | Ours to write | Their strength | Ours to write anyway |
| Cost | Most of our code already exists | Heavy rework, larger models | A server in a VM or container; two systems |

B stays available as a last-resort plug-in (method 4), not the core.

## Shape

```
 laptop mic ──┐                          ┌─► laptop actions (in process)
 phone app ───┤ WSS ► core ─► planner ───┤
 typed text ──┘        │      policy     └─► phone actions (same WSS link)
                       │      verifier
                       └─ memory, contacts, action log   (all on the laptop)
```

One Python process plus llama.cpp on 127.0.0.1, as now.

**A command:** understand → resolve (which Rahul?) → plan → confirm if needed
→ execute → verify → report.

- **Planner:** tool calling (exists), extended to several steps: up to five,
  stopping at the first failure or question.
- **Follow-ups:** each plug-in keeps its own state ("the current route"), so
  "add one more stop" edits it.
- **Resolve:** contacts, playlists and folders are looked up by the plug-in; two
  matches means asking, never guessing.

## Plug-in interface

One file per app in `adam/capabilities/`, found automatically. The core never
names an app.

```python
Capability(
    name="maps_route", description="...", params={...},
    devices={"laptop", "phone"}, risk=FREE,         # FREE | CONFIRM
    methods=[link, ui_automation],                  # best first; per device
    prepare(args, device) -> Plan(readback, steps) | Ask(question),
    execute(plan, device) -> Outcome,
    verify(plan, device)  -> DONE | NEEDS_TAP | UNCONFIRMED | FAILED,
)
```

What Adam says comes from the verify result, not from the model:

| Result | Adam says |
|---|---|
| DONE | "Done", only when a check saw it (playlist read back, window present) |
| NEEDS_TAP | "The message is ready. Press Send." |
| UNCONFIRMED | "I asked it to, but I can't check that it happened." |
| FAILED | what failed |

Checks: Spotify reads the playlist back; opening an app looks for its window;
a draft is re-read from Outlook; a Maps link is UNCONFIRMED on the laptop.

## Safety

- **Levels:** free (open, play, route), confirm (send, call, change a setting or
  profile), never (payments, banking, passwords, OTPs, permanent deletion: no
  plug-in exists and the requests are refused).
- **Confirmation** reads back the exact target and content, is bound to them,
  expires, and is cancelled by anything but a plain yes (exists).
- **Outside text is data.** Mail, messages and pages are summarised by a model
  call that has **no tools**. After reading outside text, any later action in
  that command needs a yes.
- **Stop** ends the plan between steps (voice, key, phone button).
- **Action log:** `data/actions.jsonl`, readable with `adam log`: time, device,
  action, target, content, result. Local only, never committed.

## Phone link

- **Pairing:** `adam pair` shows a QR code with the laptop's address, port,
  certificate fingerprint and a one-time code. The phone pins that certificate
  and receives its own key. `adam devices` lists them; `adam revoke` removes one.
- **Transport:** WebSocket over TLS. Unpaired connections are closed.
- **Network:** listens on the Wi-Fi address only (never VPN adapters), accepts
  private addresses only, firewall rule for Private networks, no port
  forwarding.
- **Stable address:** our own few lines of broadcast discovery, plus the address
  from the QR code. The usual mDNS library is LGPL, so it is avoided.
- **Unreachable:** a heartbeat; the app says so within about 3 s.
- **Several phones:** each reports its Android version, apps and permissions;
  methods are chosen from that.
- **Target:** the device you are speaking to unless you name one; unclear means
  asking.
- **Voice:** the phone streams microphone audio and plays the reply; speech
  recognition and synthesis stay on the laptop. Tap-to-talk first.

**Web page or app first?** The brief says web page first. A browser only allows
the microphone over trusted HTTPS, so each phone would need our certificate
authority installed: fiddly, and it lets that authority vouch for any site. An
app pins one certificate and is needed anyway. **Recommended: go straight to the
app.** The alternative is a typed-only web page first, over the same server.

## Services

| Service | Method | What leaves the laptop |
|---|---|---|
| Spotify | Web API, login with PKCE; token encrypted by Windows | your Spotify requests, to Spotify |
| Outlook (laptop, personal account) | classic Outlook automation; Graph only if that fails | nothing beyond Outlook's own sync |
| Maps | links; opened in the browser or Maps app | the route, to Google |
| WhatsApp | prefilled links; you press Send | what you send, through WhatsApp |
| YouTube, web search | links | the query |

No other traffic. The work account on the phone is not touched. If a
workplace blocks something, Adam stops.

## Models

No new downloads for slices 1-3. Loaded together today: Qwen3.5 4B (GPU),
Nemotron speech recognition, Kokoro, Smart Turn (CPU). Measured: tool choice
0.2-1.0 s; first spoken reply about 1.5 s, above the 1 s aim. **Unknown:** tool
choice was 20/20 with 8 tools; with 25 or more it may drop. Each slice
remeasures; the fallback is picking the app first, then the action.

## What happens to the existing code

| | |
|---|---|
| **Keep** | `voice/`: listening, speech, interruption, wake word, confirmations, timers, notes |
| **Change** | `tools.py` into the plug-in interface; `responder.py` into the multi-step planner |
| **New** | `phone/`: a small Android app; server, pairing and log on the laptop |
| **Reuse from the old app** | accessibility service, intent actions, contacts lookup |
| **Retire** (after the new app works) | on-phone speech and language models, model downloads, diagnostics, the sentence-pattern router. They conflict with "no AI models on the phone" |

## Slices

| | Delivers | Testable now? |
|---|---|---|
| 1 | Plug-in core, multi-step, action log; open apps and projects; Maps with stops | yes, laptop |
| 2 | Spotify playlists | yes, after you log in on the laptop |
| 3 | Outlook read, draft, send with confirmation | yes, if the account is in classic Outlook |
| 4 | Server, pairing, phone app, calls | server and pairing yes (simulated phone); app when your phone is connected |
| 5 | WhatsApp | laptop link yes; phone later |
| 6 | Voice on both | laptop yes; phone later |

Each slice: tests first, repeated runs of its commands with success rate and
time, unreliable ones labelled, then a commit. Test recipients are only the two
you named, kept in a local file.

## Decisions for you

1. Phone: straight to the app (recommended), or a web page first?
2. Action log: include message text (recommended; it stays on the laptop), or
   only who and when?
