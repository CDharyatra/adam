# Phase 0: what Adam can do, and how

> **Out of date for Spotify:** no Web API or SDK is used (see capabilities.md).

Date: 2026-12-27. Branch: `phone-agent`. **Nothing in the tables is built or
tested for this plan**; ratings are predictions from current documentation and
the existing code. Waiting for approval before Phase 1.

## The laptop

| | |
|---|---|
| CPU | Ryzen 7 5800H, 8 cores / 16 threads |
| RAM | 15.3 GB (4.2 GB free when checked) |
| GPU | RTX 3060 Laptop, 6 GB (3.9 GB free when checked) |
| Disk | C: 67 GB free, D: 820 GB free |
| Apps found | Chrome, Edge, classic and new Outlook, Spotify, VS Code, Phone Link. No WhatsApp app |

The present voice stack (speech recognition and synthesis on CPU, a 4B model on
the GPU) fits. A separate vision model alongside it probably does not; method 4
(screenshots) would need swapping models or a multimodal replacement. Not
measured.

## Where the brief's framing should change

1. **"Does multi-step things inside apps" cannot mean free-form clicking.** A
   4B model improvising taps will fail often. Each capability should be a fixed,
   tested recipe; the model only picks it and fills in the details.
2. **With Android only, the web app and the companion app can be one app.** A
   web page needs a local certificate authority installed on every phone. An app
   can carry the laptop's certificate fingerprint from the QR code, and can
   become the phone's default assistant, which Android exempts from the rule
   against starting the microphone in the background. A web page is still the
   quickest first slice and works on any device. To be decided in the design.
3. **"Verify it happened" has limits.** When you press Send yourself, Adam can
   say a draft is open, not that it was sent, unless it reads the screen after.
4. **"Internet off, Wi-Fi on" needs care on the phone.** Android may switch to
   mobile data when Wi-Fi has no internet. The app must stay on the Wi-Fi.

## Constraints checked

| Claim | Finding | Source |
|---|---|---|
| Spotify changed access in 2026 | Personal apps: owner needs Premium, up to 5 more users. Create playlist is `POST /me/playlists`, add is `POST /playlists/{id}/items`, search returns at most 10 | [access tiers](https://developer.spotify.com/documentation/web-api/concepts/access-tiers), [changelog](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide) |
| New Outlook has no COM | Classic Outlook is installed and does. Whether your account works in it is unchecked | this laptop |
| Microsoft Graph | Registering an app is documented as needing an Azure subscription and tenant; whether a personal account can avoid that is unconfirmed | [quickstart](https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-register-app) |
| Maps links | No API key. Up to 9 stops, only 3 in mobile browsers. Behaviour inside the Android app is unchecked | [Maps URLs](https://developers.google.com/maps/documentation/urls/get-started) |
| Sideloading | Developer verification is enforced in four countries, India not yet (2027). Installing over USB (adb) is not affected | [9to5Google](https://9to5google.com/2026/08/18/google-gradually-rolling-out-androids-advanced-sideloading-ahead-of-developer-verification/) |
| Accessibility on Android 17 | Blocked for non-accessibility apps only when Advanced Protection is on | [The Hacker News](https://thehackernews.com/2026/10/android-17-advanced-protection-locks.html) |
| Phone makers' blockers | Samsung's Auto Blocker can block sideloaded apps and USB commands | [Samsung](https://www.samsung.com/in/support/mobile-devices/protect-your-galaxy-device-with-the-new-auto-blocker-feature/) |
| Background limits | Apps cannot open screens from the background without an exemption such as "display over other apps"; a microphone service cannot start there except for cases such as the default assistant | [activity starts](https://developer.android.com/guide/components/activities/background-starts), [services](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start) |
| WhatsApp automation | Its guidelines allow suspending accounts that automate. Prefilled links with your own tap are the safe route | [guidelines](https://www.whatsapp.com/legal/messaging-guidelines?lang=en) |
| `.local` address | Android resolves it from version 12, not over VPN or mobile data. Chrome behaviour unconfirmed; keep the IP in the QR code as a fallback | [DNS resolver](https://source.android.com/docs/core/ota/modular-system/dns-resolver) |

## Capability matrix

Rating: **solid** (documented route), **fragile** (UI automation, breaks when
the app changes), **tap** (needs your tap to finish), **no**.
Risk: **free** runs at once, **confirm** reads back first.
Effort: S, M, L, relative.

"Phone" means the companion app with the permissions it asks for.

### Your examples

| Command | Risk | Laptop | Phone | Effort |
|---|---|---|---|---|
| Message Rahul on WhatsApp | confirm | WhatsApp Web link, **tap** | `wa.me` link, **tap** | S |
| Change WhatsApp photo to last download | confirm | WhatsApp Web clicks, **fragile**, ban risk | accessibility taps, **fragile**, ban risk | L |
| New Spotify playlist with three songs | free | Web API, **solid** (needs Premium, your developer app); without, **fragile** | same API from the laptop, **solid** | M |
| Directions to the airport | free | Maps in browser, **solid** | Maps link, **solid** | S |
| "Add a stop at a petrol pump" | free | Adam keeps the route and reopens it, **solid**; which pump Maps picks is its choice | same, **solid** | S |
| Summarise unread Outlook mail | free | classic Outlook, **solid** if your account is in it; else Graph | laptop reads it, phone shows it | M |
| Draft a reply | free | saved as draft, **solid** | from the laptop, **solid** | S |
| Send that reply | confirm | **solid** | from the laptop, **solid** | S |
| Call Mum | confirm | Phone Link dialer, **tap**; or route to phone | direct call, **solid** | S |
| Open VS Code and my Adam project | free | `code <folder>`, **solid** | **no** (laptop only) | S |

### Others you are likely to want

| Command | Risk | Laptop | Phone | Effort |
|---|---|---|---|---|
| Open an app | free | **solid** (built) | intent, **solid** | S |
| Play / pause / next / volume | free | media keys, **solid** (built, not tried for real) | media keys, **solid** | S |
| Play a named song or playlist | free | Spotify API, **solid** with Premium | intent or API, **solid** | S |
| Timer, alarm, reminder | free | Adam's own, **solid** (built) | clock intent, **solid** | S |
| Notes: save, read, delete | delete: confirm | **solid** (built) | via laptop, **solid** | S |
| What's on my calendar / add an event | add: confirm | classic Outlook, **solid** | calendar permission, **solid** | M |
| Send an SMS | confirm | route to phone | compose screen **tap**; direct send **solid** | S |
| Read my notifications | free | **fragile** | notification access, **solid** | M |
| Read / answer WhatsApp messages | confirm | **fragile**, ban risk | notification reply, **fragile**, ban risk | L |
| Search the web | free | browser, **solid** | browser, **solid** | S |
| Open a YouTube video | free | search page, **solid**; playing a chosen result **fragile** | same | M |
| Send this file or photo to my laptop / phone | confirm | over the paired link, **solid** | share sheet, **solid** | M |
| Torch, do-not-disturb, brightness | free | brightness **solid** on the built-in screen | torch **solid**; DND needs permission | M |
| Wi-Fi or Bluetooth on/off | confirm | **fragile** | **tap** (Android blocks apps from toggling) | M |
| Lock the screen / sleep | confirm | **solid**; asleep, the phone loses the laptop | lock via accessibility, **solid** | S |
| Wake the laptop from the phone | free | not from sleep reliably, **no** promise | - | - |
| Payments, banking, passwords, OTPs, permanent deletion | never | refused | refused | - |

## For every phone, not one model

The app reports its Android version, installed apps and granted permissions
when it pairs, and the laptop picks a method from that. Several phones can be
paired, each revocable. Only one phone is available for testing; others will be
labelled untested.

## Needed from the laptop setup

- The Wi-Fi network must be marked Private for a private-only firewall rule.
- The server listens on the Wi-Fi address only, never on VPN adapters.
- The laptop must not sleep while you want the phone to reach it.

## Open questions (they change the design)

1. Do you have Spotify Premium?
2. Is your Outlook account personal or from work, and does classic Outlook show
   it?
3. Which contacts may be used for test messages and calls?
4. Is Advanced Protection or Auto Blocker on, and may it be changed to install
   Adam?
