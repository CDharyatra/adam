# Android app and laptop: plan, messages and audit

Date: 2026-12-27. **Awaiting approval. The app and the laptop server are not
written.** This replaces the web-page phone plan; no web page or web server had
been built. Publishing problems are in [publishing.md](publishing.md), licences
in [licences.md](licences.md).

## Shape

```
 Android app (mic, speaker, screen, GPS, actions)
        │  WebSocket over TLS, pinned certificate, same Wi-Fi only
        ▼
 Laptop: server ► speech to text ► planner ► capabilities ► speech
                  place search, memory, confirmations, log
```

- One new app in Kotlin and Compose, in `phone/`. Target SDK 37 (Play needs at
  least 36). No AI models in it.
- The old app in `app/` uses an accessibility service and on-phone models, so
  none of its app code is carried over as it stands. Its intent and contact code
  is a reference. It stays in the repo until you say to delete it.
- App name and ID are set in one file.

## Reused from what exists

| Built | Use |
|---|---|
| Voice pipeline, timers, notes, confirmations, action log | unchanged, behind the server |
| Plug-in capabilities, multi-step commands | unchanged |
| Place index, importer, `add` / `update` / `status`, stop selection | unchanged |
| Maps capability | returns a typed `maps_route` action instead of a link |
| Per-device targeting ("on my laptop") | unchanged |
| `cryptography`, `segno` packages | server certificate and QR code |

## Messages (protocol version 1)

JSON text frames `{"v":1,"type":...,"id":...}`; audio is binary 16-bit mono PCM.

| From phone | Fields |
|---|---|
| `hello` | app version, protocol range, Android version, supported actions, granted permissions |
| `pair` | one-time code, device name, public key |
| `auth` | signature over the laptop's challenge (key held in Android Keystore) |
| `say` | text, location {lat, lon, accuracy_m, age_s} |
| `listen_start` / `listen_end` | sample rate, location; audio frames between |
| `confirm` | id, yes or no |
| `result` | action id, `done` / `opened` / `needs_tap` / `denied` / `failed`, detail |
| `stop` | - |

| From laptop | Fields |
|---|---|
| `challenge`, `welcome` | nonce; protocol, laptop name, map regions and data age |
| `heard` | transcript, partial or final |
| `reply` | text to show; `speak_start` / audio / `speak_end` |
| `action` | id, name, typed arguments |
| `ask` | id, exact read-back, expiry |
| `error` | code (`unpaired`, `version`, `busy`, ...), message |

The only actions the app accepts; unknown names or fields are refused:

| Action | Arguments | How | Can report |
|---|---|---|---|
| `maps_route` | destination and stops {lat, lon, name} | Maps link | opened |
| `open_app` | package name the phone itself reported | launch intent | opened |
| `open_media` | service, kind, id | app link | opened |
| `media` / `volume` | command | Android media keys and audio manager | done |
| `set_timer` / `set_alarm` | time, label | clock intent | opened |
| `call` (confirm) | number | call intent | opened |
| `compose` | SMS or WhatsApp, number, text | prefilled; you press send | needs_tap |

No arbitrary URLs, code or shell commands. Versions that don't overlap get a
clear "update the app/laptop" error.

**One limit to know:** once Adam opens Maps, Adam's app is in the background,
and Android stops it opening a second app. A command that needs two apps on the
phone opens the first and offers the second as a notification to tap.

## Connection

Laptop found by our own broadcast on the local network, with manual IP as the
fallback. The QR code carries address, port, certificate fingerprint and
one-time code. `adam devices` and `adam revoke`. Listens on the Wi-Fi address
only; firewall rule for private networks. Heartbeat: "laptop not reachable"
within 5 s, then reconnect. Android 17 needs the local network permission,
asked at pairing.

## Audit

| Capability | Laptop | Phone | Missing for the phone | In step |
|---|---|---|---|---|
| Typed chat and answers | works | no | app, server, pairing | 1 |
| Directions, stops, follow-ups | built, being tested on real data | no | app action, GPS | 2 |
| Open apps | works | no | `open_app`, list of installed apps | 2 |
| Media and volume | built, keys not tried for real | no | `media`, `volume` | 2 |
| Notes; timers set, list, cancel | works | no | server; phone alarm via clock app | 1, 4 |
| VS Code projects | works | no | from the phone it runs on the laptop; no VS Code on Android | 1 |
| Voice, interruption | works | no | audio both ways, stop | 3 |
| Wake word | works | no | foreground service, own wake model | 5 |
| Calls, WhatsApp, SMS | not built | no | actions and contacts | 4 |
| Spotify playlists, Outlook | not built | no | laptop capabilities, sign-in | 4 |
| Action log | works | no | shown in the app | 3 |

## Steps (each ends with a test on your phone and a commit)

0. This plan.
1. App installs, pairs by QR, typed command gets a reply. Test: unpaired phone,
   revoke, laptop asleep, version mismatch.
2. Open apps and a route with a chosen stop from phone GPS. Test: Bangalore,
   Delhi, Mumbai, Chennai, Kolkata, a small town, a highway (mock locations);
   permission refused; Wi-Fi drop.
3. Voice in and out, interruption. Response time measured.
4. Calls, Spotify, Outlook, prefilled messages (only to contacts you name).
5. Wake word; battery measured.
6. Windows installer, tested in a clean account or VM.

Development installs are over USB with adb.
