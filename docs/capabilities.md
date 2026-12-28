# What Adam can do, app by app

The target list is the owner's (research already done; Spotify's developer policy bans voice
assistants from using its platform). Look something up again only if a method fails.

**Mark**: OK documented or standard method · TEST prove it on real devices · HAND Adam opens the
place, you finish · NO not built.

**Status**: **works** (checked on the real device) · **built** (not yet checked there) ·
**broken** · **none** (not built) · **hand** (hands over) · **n/a**.

Last updated 2026-12-28. "Typed" means the command was typed, not spoken.

## Spotify

No Web API or SDK is used or planned. Publishing blocker: clear voice control with Spotify in
writing. Spotify's screens are not automated.

| Feature | Mark | Laptop | Phone | Last result |
|---|---|---|---|---|
| Play, pause, next, previous | OK | works | works | Phone, typed, Spotify, 5/5 each. Laptop, typed, a browser player, 5/5 each; not Spotify itself |
| Seek | OK | works | none | Laptop 5/5 in a browser player |
| Stop, shuffle, repeat | TEST | none | none | |
| What's playing | TEST | works | none | Phone says it can't see what is playing |
| Play a song, artist or album | TEST | n/a | none | |
| Search for a song, you press play | TEST | none | n/a | |
| Playlist, queue, like, follow | HAND | none | none | |

## YouTube

| Feature | Mark | Laptop | Phone | Last result |
|---|---|---|---|---|
| Play, pause, seek, volume, mute | OK | works (media controls, system volume) | works except seek | Laptop mute checked; laptop volume up/down only unit-tested |
| Player shortcuts (speed, captions, full screen and so on) | OK | none | hand | |
| Skip to a time | TEST | none | none | |
| Next, previous, speed, title and channel | TEST | next/previous works | next/previous built, unconfirmable | |
| Search | OK | works | built | Laptop, typed 2026-12-27. Phone not rerun since the fix |
| Play a video, latest from a channel, "the second one" | OK | none | none | Needs a YouTube API key |
| Channel, Shorts, subscriptions, history, Watch Later by link | TEST | none | none | |
| Like, dislike, subscribe, playlists, comment | OK | none | none | Needs Google sign-in |
| Read or change the real Watch Later or history | NO | n/a | n/a | Offer an "Adam Watch Later" playlist |

API limits (about 100 searches and 10,000 units a day) are shared by all users of the app: a
publishing blocker.

## WhatsApp

| Feature | Mark | Laptop | Phone | Last result |
|---|---|---|---|---|
| Open WhatsApp | OK | works (web) | works | Phone, spoken 2026-12-27 |
| Open a chat, prefill a message | OK | none | none | Adam says it can't |
| Share a photo, file, link, location | TEST | n/a | none | |
| Calls, status, groups, profile, block, delete | HAND | none | none | |
| Archive, mute, pin, unread, new chat, search | TEST | none (ask first) | n/a | |
| Send automatically, bulk, unofficial libraries | NO | n/a | n/a | |
| Read new messages | OK with notification access | none | none | Ask first |

## Google Maps

| Feature | Mark | Laptop | Phone | Last result |
|---|---|---|---|---|
| Directions with stops (3 at most) | OK | built | built | Was refused outright on the phone; fixed 2026-12-28, not yet tried. Starts from saved home: the phone's location is not sent |
| Search nearby, nearest | OK | built | built | Same |
| Show a place, start navigation | OK | none | none | |
| Travel modes, avoid tolls, highways, ferries | OK | none (driving only) | none | |
| Street View | OK | n/a | none | |
| Transit, satellite, traffic; change mid-trip | TEST | stops can be added or changed | built | Same |
| Save a place, share location, offline maps, reviews | HAND | home and office are saved by Adam | none | |

## Outlook (Microsoft Graph)

| Feature | Mark | Laptop | Phone | Last result |
|---|---|---|---|---|
| Read, search, summarise, draft, reply, forward, move, mark, categorise, attachments | OK | none | none | Needs Microsoft sign-in |
| Flag for follow-up | TEST | none | none | |
| Send and delete, with confirmation | OK | none | none | Test with a mail to yourself and check for a bounce |

## Phone features

| Feature | Mark | Status | Last result |
|---|---|---|---|
| Open an app | OK | works | Spoken 2026-12-27 |
| Call a contact, after a yes | OK | built | Not yet tried on the phone |
| Media volume, mute | OK | works (unmute fix not rerun) | Typed |
| Alarm, timer, show alarms | OK | built | Set in the phone's clock (2026-12-28); needs the new app installed. Until then kept on the laptop, which now announces it |
| Calendar event, contact, SMS or email draft | OK | none | |
| Camera, settings pages | OK | none (apps only) | |
| Torch | OK | none | |
| Brightness, Do Not Disturb | TEST | none | Each needs special access |
| Cancel or snooze an alarm, read today's calendar | TEST | none | |
| Wi-Fi, Bluetooth, data, aeroplane, hotspot, location, dark mode, battery saver | HAND | none | |
| AppFunctions, SMS and call log access | NO | n/a | |

## Laptop features

| Feature | Mark | Status | Last result |
|---|---|---|---|
| Open an app or website | OK | works | Typed |
| Close, switch, minimise, maximise, arrange windows | OK | none (switches to an already open one) | |
| System volume, mute, media controls | OK | works (volume up/down unit-tested only) | |
| Per-app volume | OK | none | |
| Windows settings pages | OK | opens Settings only | |
| Brightness, dark mode, Bluetooth, Wi-Fi, night light | TEST | none | Warn before turning Wi-Fi off |
| Files, folders, screenshot, lock | OK | none (opens listed code projects) | |
| Shut down, restart, sleep | OK | none | |
| Browser: open, search, tabs, back, refresh, find, zoom, bookmark | OK | open and YouTube search only | |
| Type what I dictate, notes, reminders | TEST | works (typed into a text file; notes; reminders only while laptop voice runs) | |
| Clipboard | TEST | none | |
