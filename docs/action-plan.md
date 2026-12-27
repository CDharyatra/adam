# Actions on laptop and phone

Date: 2026-12-27. Approved. Ratings are expectations until each
step is verified on real devices. **Solid**: a documented system or service
feature. **Fragile**: depends on another app's screen or undocumented
behaviour. **Hand over**: Adam gets you as close as it can.

| Action | Laptop | Phone | Method | Needs |
|---|---|---|---|---|
| Search YouTube | Solid | Solid | 1: search link | nothing |
| Play latest video of a channel | Solid* | Solid | 3 + 1: Data API, then video link | API key. *The browser may block autoplay; Adam checks and presses play |
| Pause, resume, next | Solid | Solid | 2: Windows media controls / Android media keys | nothing |
| Back 30 seconds | Solid | Solid with notification access, else hand over | 2 | optional notification access |
| Like this video | Solid if Adam started it, else fragile | Solid if Adam started it, else hand over | 3 (rate by id); 5 on laptop | YouTube sign-in |
| Play a song | Solid with Web API, else hand over (opens search) | Likely solid, untested | 3; phone: 1 (play-from-search intent) | laptop: Premium + client ID |
| Play my playlist | Same | Fragile by intent, solid with Web API | 1 or 3 | sign-in for Web API |
| Skip, previous | Solid | Solid | 2 | nothing |
| Shuffle on | Solid | Solid with Web API, else hand over | 3 | Premium |
| What's playing? | Solid | Needs notification access or Web API | 2 or 3 | one of the two |
| Create playlist, add this song | Unconfirmed | Unconfirmed | 3 | Premium; endpoint availability in development mode not verified |
| Open a WhatsApp chat | Needs the phone's contact; desktop WhatsApp | Solid | 1: wa.me link | contacts |
| Prefill a WhatsApp message (you send) | Same | Solid | 1 | contacts. Groups: not possible |
| Call someone | Not possible (ask the phone) | Solid, after you confirm | 1 | contacts, phone permission |
| Set a named alarm | Solid while Adam runs | Solid, checked against the next alarm | 1 | alarm permission |
| Open any installed app | Solid (extend beyond today's list) | Done | 1 | nothing |
| Directions with a fuel stop | Solid after map import | Solid after map import | 1: Maps link | location; India import and road tiles |
| Summarise unread Outlook mail | Solid to read; summary quality untested | Same (laptop does the work) | 3: Microsoft Graph | Microsoft sign-in |
| Draft a reply (you send) | Solid | Solid | 3 | Microsoft sign-in |
| "Turn on dark mode" | Hand over | Hand over: Display settings | 1 | nothing |

AppFunctions is not used: calling other apps' functions is, as far as found,
limited to system assistants. No accessibility service.

## Setup you would do (none before the step that needs it)

Keys and tokens live in `voice/data/`, which git ignores.

**YouTube (step 3)**: console.cloud.google.com > new project > enable "YouTube
Data API v3" > Credentials > Create API key > restrict it to that API. Liking
also needs an OAuth client of type "Desktop app", with you as a test user.
Limits: 10,000 units a day; secondary sources say searches now have their own
limit of 100 a day. Check the quota page.

**Spotify (step 4)**: needs Premium. developer.spotify.com/dashboard > Create
app > redirect URI `http://127.0.0.1:8888/callback` > Web API. Give Adam the
Client ID only (PKCE, no secret). Limit: 5 users per app.

**Microsoft (step 6)**: entra.microsoft.com > App registrations > New > accounts:
include personal Microsoft accounts > platform "Mobile and desktop", redirect
`http://localhost` > allow public client flows > delegated permissions
`Mail.ReadWrite`, `offline_access`.

## Decisions (old app removed; laptop-off voice approved; notification access only if Play allows it, not yet confirmed)

1. **Old app** (`app/`): it contains an accessibility service. Recommended:
   delete the folder (git keeps history) and uninstall it from the phone.
   Alternative: strip the service and keep the rest, which means rewriting the
   parts that depend on it.
2. **Laptop off** (section 8): typed commands only, or also voice using Android's
   built-in on-device recogniser? The second is not a model we ship, works
   offline, and needs no cloud.
3. **Notification access**: allow asking for it (seek, "what's playing")? Whether
   Google Play accepts it for this use is not confirmed.

## Order

2 media controls, 3 YouTube, 4 Spotify, 5 WhatsApp, 6 calls/alarms/Maps/Outlook,
7 multi-step and follow-ups, 8 default assistant and panel (check the side button
on the test phone), 9 wake word and laptop-off, 10 installer and Play
preparation. Each step: 5 runs per command, worded differently, on real devices.
