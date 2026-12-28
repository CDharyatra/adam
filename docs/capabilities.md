# What Adam can do, app by app

The target list is the owner's (Part B of the context brief; the research is done, so look
something up again only if a method fails). If a real test contradicts it, trust the test and say so.

**Mark**: OK documented or standard method · TEST prove it on real devices · HAND Adam opens the
place, you finish · NO not built.

**Status**: **works** (checked on the real device) · **built** (not yet checked there) ·
**none** (not built) · **n/a**.

Last updated 2026-12-28. "Typed" means the command was typed, not spoken.

## Spotify

Spotify's developer policy bans voice assistants and AI agents from controlling it through its
platform, and bans putting its content into AI models. So: no Web API or SDK, no sign-in or keys,
no automating its screens. Publishing blocker until Spotify clears it in writing.

| Feature | Mark | Laptop | Phone | Note |
|---|---|---|---|---|
| Play and pause | OK | built | works | Phone, typed, 5/5. Laptop checked with a browser player, not Spotify |
| Next and previous | OK | built | works | Same |
| Seek | OK | built | none | Phone needs notification access |
| Stop | TEST | none | none | |
| Shuffle | TEST | none | none | |
| Repeat | TEST | none | none | |
| What's playing | TEST | built | none | Phone needs notification access |
| Play a song, artist or album | TEST | n/a | built | Android play-from-search, 2026-12-28; needs the new app |
| Search for a song, you press play | TEST | built | n/a | Phone can search too |
| Create a playlist | HAND | none | none | |
| Add to a playlist | HAND | none | none | |
| Queue | HAND | none | none | |
| Like | HAND | none | none | |
| Follow | HAND | none | none | |
| Spotify Web API or SDK | NO | n/a | n/a | Never built |

## YouTube

Laptop player: Windows media controls first, then YouTube's shortcuts, sent only after
confirming the YouTube tab is focused. API limits (about 100 searches and 10,000 units a day,
about 50 units a change) are shared by all users: use the API only when an exact video is needed,
cache where the terms allow, handle running out politely. Publishing blocker.

| Feature | Mark | Laptop | Phone | Note |
|---|---|---|---|---|
| Play and pause (K) | OK | built | built | Laptop through media controls, checked with a browser player |
| Back and forward 10 s (J, L) | OK | built | none | Phone seek needs notification access |
| 5 s steps (arrows) | OK | none | n/a | |
| Restart (0) | OK | none | none | |
| Jump to 10-90% (1-9) | OK | none | n/a | |
| Mute (M, or device volume) | OK | built | built | |
| Volume, louder and quieter | OK | built | works | Laptop is system volume, unit-tested only |
| Speed faster and slower | OK | none | n/a | |
| Captions (C) | OK | none | n/a | |
| Full screen (F) | OK | none | n/a | |
| Next video (Shift+N) | OK | built | n/a | |
| Previous in playlist (Shift+P) | OK | built | n/a | |
| Search box (/) | OK | none | n/a | |
| Skip to a given time | TEST | none | none | Media seek, or a link with a timestamp |
| Next and previous on the phone | TEST | n/a | built | Cannot be confirmed without notification access |
| Speed on the phone | TEST | n/a | none | |
| Title and channel of what's playing | TEST | built | none | Phone needs notification access |
| Quality, captions, full screen on the phone | HAND | n/a | none | |
| Search by results link | OK | works | built | Laptop, typed 2026-12-27 |
| Play a named video | OK | none | none | Needs API key |
| Latest video from a channel | OK | none | none | Needs API key |
| "Play the second one", saying its title | OK | none | none | Fetch the list by API first |
| Open a channel | TEST | none | none | |
| Open Shorts, subscriptions, history, Watch Later | TEST | none | none | By link |
| Like | OK | none | none | Needs Google sign-in |
| Dislike | OK | none | none | |
| Remove rating | OK | none | none | |
| Subscribe and unsubscribe | OK | none | none | |
| Create, rename, delete playlists | OK | none | none | Delete asks first |
| Add and remove videos in a playlist | OK | none | none | |
| List my playlists | OK | none | none | |
| Comment, read back and confirmed | OK | none | none | |
| "Watch later" into an "Adam Watch Later" playlist | OK | none | none | |
| Read or change the real Watch Later or history | NO | n/a | n/a | The API blocks it |

## WhatsApp

| Feature | Mark | Laptop | Phone | Note |
|---|---|---|---|---|
| Open a chat by contact | OK | none | none | Only with a message so far |
| Prefill a message, you tap send | OK | none | built | 2026-12-28. Needs the new app installed. Laptop needs contact sync |
| Share a photo, file, link or location | TEST | n/a | none | You choose the chat and send |
| Voice or video call | HAND | none | none | |
| Status | HAND | none | none | |
| Groups | HAND | none | none | |
| Profile photo | HAND | none | none | |
| Disappearing messages | HAND | none | none | |
| Block | HAND | none | none | |
| Delete | HAND | none | none | |
| Archive, mute, pin, mark unread | TEST | none | n/a | Ask before building; read shortcuts in the installed app |
| New chat and search | TEST | none | n/a | Same |
| Read out new messages | TEST | none | none | Needs notification access; ask first |
| Send automatically or in bulk | NO | n/a | n/a | |
| Unofficial libraries | NO | n/a | n/a | |

## Google Maps

Always resolve real places first with Adam's place search. Phone location is not sent to the
laptop yet, so routes from the phone start from saved home.

| Feature | Mark | Laptop | Phone | Note |
|---|---|---|---|---|
| Show a place | OK | none | none | |
| Search nearby | OK | built | built | |
| Directions | OK | built | built | Phone was refused outright until 2026-12-28 |
| Start navigation | OK | n/a | none | |
| Drive, walk, cycle, two-wheeler | OK | none | none | Driving only today |
| Avoid tolls, highways, ferries | OK | none | none | |
| Add stops, 3 at most on the phone | OK | built | built | Maps links, not the navigation intent |
| Street View | OK | n/a | none | |
| Transit directions | TEST | none | none | |
| Satellite and traffic views | TEST | none | none | |
| Add a stop or avoid tolls mid-trip | TEST | built | built | Stops only; reopens the route |
| Save a place | HAND | none | none | Adam saves home and office itself |
| Share live location | HAND | n/a | none | |
| Download offline maps | HAND | n/a | none | |
| Reviews | HAND | none | none | |

## Outlook

Microsoft Graph with the owner's personal account. Developers reported mail sent this way from
personal Outlook.com accounts bouncing in late 2026: test with a mail to yourself and check for a
bounce before saying it was sent.

| Feature | Mark | Laptop | Phone | Note |
|---|---|---|---|---|
| Read | OK | none | none | Needs Microsoft sign-in |
| Search | OK | none | none | |
| Filter | OK | none | none | |
| Summarise | OK | none | none | |
| Draft | OK | none | none | |
| Reply | OK | none | none | |
| Reply all | OK | none | none | |
| Forward | OK | none | none | |
| Move to a folder | OK | none | none | |
| Mark read or unread | OK | none | none | |
| Categorise | OK | none | none | |
| Set importance | OK | none | none | |
| Attachments | OK | none | none | |
| Flag for follow-up | TEST | none | none | |
| Send, after reading back recipient, subject and body | OK | none | none | |
| Delete to Deleted Items, confirmed, never permanently | OK | none | none | |

## Phone features

| Feature | Mark | Laptop | Phone | Note |
|---|---|---|---|---|
| Alarm with time, days and label | OK | n/a | built | Days not built. Needs the new app installed |
| Timer | OK | n/a | built | Needs the new app installed |
| Show alarms | OK | n/a | built | Needs the new app installed |
| Add a calendar event | OK | n/a | none | |
| Add or edit a contact | OK | n/a | none | |
| Draft an SMS or email | OK | n/a | none | |
| Open the camera for photo or video | OK | n/a | none | |
| Open any app | OK | n/a | works | Spoken 2026-12-27 |
| Open any link | OK | n/a | built | |
| Open any settings page | OK | n/a | none | |
| Call a contact after confirmation | OK | n/a | built | |
| Media volume and mute | OK | n/a | works | Unmute fix not rerun |
| Torch | OK | n/a | none | |
| Brightness | TEST | n/a | none | Special access, granted once |
| Do Not Disturb | TEST | n/a | none | Special access, granted once |
| Cancel or snooze an alarm | TEST | n/a | none | |
| Read today's calendar | TEST | n/a | none | |
| Wi-Fi, Bluetooth, mobile data, aeroplane mode, hotspot | HAND | n/a | none | Open the exact page |
| Location, dark mode, battery saver | HAND | n/a | none | Same |
| Android AppFunctions | NO | n/a | n/a | Only approved system assistants |
| SMS and call log access | NO | n/a | n/a | Do not add now |

## Laptop features

| Feature | Mark | Laptop | Phone | Note |
|---|---|---|---|---|
| Open an app | OK | works | n/a | |
| Close an app or window | OK | none | n/a | |
| Switch windows | OK | built | n/a | Only by "open X" when already open |
| Minimise, maximise, arrange windows | OK | none | n/a | |
| System volume | OK | built | n/a | |
| Per-app volume | OK | none | n/a | |
| Mute | OK | works | n/a | |
| Media controls for any player | OK | works | n/a | |
| Any Windows settings page | OK | none | n/a | Only the Settings front page |
| Brightness, dark mode, night light | TEST | none | n/a | |
| Bluetooth and Wi-Fi | TEST | none | n/a | Warn that turning Wi-Fi off cuts off the phone |
| Find and open files | OK | none | n/a | |
| Rename, move, copy files; create folders | OK | none | n/a | |
| Delete to the Recycle Bin, confirmed | OK | none | n/a | |
| Screenshot | OK | none | n/a | |
| Lock | OK | none | n/a | |
| Shut down, restart, sleep, confirmed | OK | none | n/a | |
| Browser: open a site | OK | built | n/a | Listed sites only |
| Browser: search the web | OK | none | n/a | |
| New, close and reopen tab | OK | none | n/a | |
| Back and refresh | OK | none | n/a | |
| Find on page, zoom, bookmark | OK | none | n/a | |
| Clipboard | TEST | none | n/a | |
| Notes | TEST | built | n/a | |
| Reminders | TEST | built | n/a | |
| Type what I dictate | TEST | works | n/a | Into a Notepad file |

## Apps not listed

Open it, use its links and media controls if it has any, and be honest about the rest.
