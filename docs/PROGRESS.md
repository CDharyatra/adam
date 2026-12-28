# Progress: read this at the start of every session

**First:** check `voice/data/conversations.jsonl`, `unsupported.jsonl` and `voice_timings.jsonl`
for failed, misunderstood or unsupported requests, and fix them by cause.

Full wording of Parts A, B, C: [context-brief.md](context-brief.md). Design:
[context-design.md](context-design.md). Status per feature: [capabilities.md](capabilities.md).

## Build order

- [x] Phone timers and maps delivery; nothing done unasked (88322f6)
- [ ] Voice tests 2-8 on the real phone (test 1 passed 2026-12-27, 1.3 s)
- [ ] Context (Part A), with WhatsApp open chat and prefill. So far (2026-12-28, tests and real
      model with a simulated phone, **not on the real phone**): encrypted record, message asked
      for and filled in, which-contact question, "her", cancel, interruption, stale-task
      question, "new conversation", 30-minute expiry, logs without names or message text.
      Added: repeat, undo, "same for …", "the other one", "I said X not Y", "I meant Spotify",
      "on my laptop instead", alarm asked for and "make it 7 instead" (tests only).
      Also built, **not yet run on the real phone**: contact copy to the laptop, names by sound,
      remembered choice, open a chat with no message, chat links from the laptop.
      Next: speech hints (untested whether the speech model takes them), result lists, "on my laptop instead", times,
      groups, choices remembered, then the 50+ conversations
- [ ] Hindi-English speech: compare local multilingual models on the owner's voice; show results
      before switching; no worse English, no noticeably slower replies
- [ ] Media controls
- [ ] YouTube
- [ ] Phone features
- [ ] Laptop features
- [ ] Maps
- [ ] Outlook
- [ ] WhatsApp (the rest)
- [ ] Spotify changes

Continue without being asked for each feature. Stop only for a new permission, a cost, or a real
design decision; carry on with whatever is not blocked. Commit each part.

## Voice tests (real phone, one at a time, check logs after each)

- [x] 1. A sum, answer heard
- [ ] 2. Open YouTube, then "search for lo-fi beats", without tapping. Run 2026-12-28: follow-ups
      without tapping worked; owner to confirm the results appeared
- [ ] 3. Interrupt a long answer halfway
- [ ] 4. Pause a second mid-sentence
- [ ] 5. Call a named contact, answer "no"
- [ ] 6. Repeat 1 and 2 with Bluetooth, and with music playing
- [ ] 7. Wi-Fi off mid-sentence, then on
- [ ] 8. Laptop, follow-up on phone, then laptop again

Open: 1.5 s target not met every time; Indian English not measured; garbled speech should get a
question, not "I can't do that yet". 2026-12-28 session: replies took 1.2-3.8 s.
Not built, asked for in it: read web results ("search the thought of the day and type it").

## Part A: context

- [ ] A1 The WhatsApp example works spoken: asks for the message, fills the chat, you tap send
- [ ] A2 Record: active app and device; unfinished task; last question; last person, place,
      video, song, mail, file, alarm, event; last result list; last actions and outcomes; what
      is playing per device. Updated from what really happened
- [ ] A3 Order: said explicitly; answer to the question; unfinished task; active app; recent
      things; usual choice learned from past use; one short question. No forced wrong fit
- [ ] A4 Same app follow-ups
- [ ] A4 Same words, different app
- [ ] A4 Missing details, and changing them ("make it 7 instead")
- [ ] A4 Several requests at once
- [ ] A4 Switching what to do about a person
- [ ] A4 Things: follow-ups about a place or video, across apps
- [ ] A4 Corrections change only the wrong part
- [ ] A4 Interruptions, then return to the question
- [ ] A4 "Leave it", "cancel that", "never mind"
- [ ] A4 "Do that again", "undo that", "same thing for ..."
- [ ] A4 Relative times
- [ ] A4 Devices: "on my laptop instead"; one conversation across both
- [ ] A4 Groups: "both", "all three", "the first two"
- [ ] A4 Cut off: remember what was said and done
- [ ] A4 Long pauses do not end the conversation
- [ ] A4 Short replies refer to the last question
- [ ] A4 Mixed Hindi-English
- [ ] A5 Names by sound; contact names as speech hints if possible; ask between matches,
      remember the choice, let it change; never guess a number; country codes
- [ ] A6 Expiry, adjustable: question 2 min; active app 10 min; people and things to the end of
      the conversation; ask after a long gap; "new conversation" clears
- [ ] A7 Confirm with the real person and app; "yes" only for the latest unexpired question;
      assumptions said aloud; front window checked on laptop, phone only what Adam opened;
      message text never an instruction; message contents not kept; context used is logged

### Contacts (owner's conditions)

Built and covered by tests; boxes are ticked after the check on the real phone. If the phone
forgets the laptop while unreachable, the laptop keeps the copy until `revoke` or "forget my
contacts".

- [ ] Names and numbers only
- [ ] Sent only over the paired encrypted link; stored encrypted on the laptop, outside git
- [ ] Never written to logs
- [ ] Kept in sync with edits and deletions
- [ ] Deleted on unpair and on "forget my contacts"
- [ ] Everything else works if access is refused
- [ ] docs/publishing.md: other users are told clearly and agree before copying

### Logs

- [x] No message text; keep time, device, action, app, context used, missing details, result, error

## Part B: features

A box is ticked when it works on every device it applies to, checked on the real device.
[OK] standard method · [TEST] prove it · [HAND] open the place, the owner finishes · [NO] not built.

### Spotify

- [ ] Play and pause [OK]
- [ ] Next and previous [OK]
- [ ] Seek [OK]
- [ ] Stop [TEST]
- [ ] Shuffle [TEST]
- [ ] Repeat [TEST]
- [ ] What's playing [TEST]
- [ ] Play a song, artist or album [TEST]
- [ ] Search for a song, you press play [TEST]
- [ ] Create a playlist [HAND]
- [ ] Add to a playlist [HAND]
- [ ] Queue [HAND]
- [ ] Like [HAND]
- [ ] Follow [HAND]
- [x] Spotify Web API or SDK [NO] (not building)

### YouTube

- [ ] Play and pause (K) [OK]
- [ ] Back and forward 10 s (J, L) [OK]
- [ ] 5 s steps (arrows) [OK]
- [ ] Restart (0) [OK]
- [ ] Jump to 10-90% (1-9) [OK]
- [ ] Mute (M, or device volume) [OK]
- [ ] Volume, louder and quieter [OK]
- [ ] Speed faster and slower [OK]
- [ ] Captions (C) [OK]
- [ ] Full screen (F) [OK]
- [ ] Next video (Shift+N) [OK]
- [ ] Previous in playlist (Shift+P) [OK]
- [ ] Search box (/) [OK]
- [ ] Skip to a given time [TEST]
- [ ] Next and previous on the phone [TEST]
- [ ] Speed on the phone [TEST]
- [ ] Title and channel of what's playing [TEST]
- [ ] Quality, captions, full screen on the phone [HAND]
- [ ] Search by results link [OK]
- [ ] Play a named video [OK]
- [ ] Latest video from a channel [OK]
- [ ] "Play the second one", saying its title [OK]
- [ ] Open a channel [TEST]
- [ ] Open Shorts, subscriptions, history, Watch Later [TEST]
- [ ] Like [OK]
- [ ] Dislike [OK]
- [ ] Remove rating [OK]
- [ ] Subscribe and unsubscribe [OK]
- [ ] Create, rename, delete playlists [OK]
- [ ] Add and remove videos in a playlist [OK]
- [ ] List my playlists [OK]
- [ ] Comment, read back and confirmed [OK]
- [ ] "Watch later" into an "Adam Watch Later" playlist [OK]
- [x] Read or change the real Watch Later or history [NO] (not building)

### WhatsApp

- [ ] Open a chat by contact [OK]
- [ ] Prefill a message, you tap send [OK]
- [ ] Share a photo, file, link or location [TEST]
- [ ] Voice or video call [HAND]
- [ ] Status [HAND]
- [ ] Groups [HAND]
- [ ] Profile photo [HAND]
- [ ] Disappearing messages [HAND]
- [ ] Block [HAND]
- [ ] Delete [HAND]
- [ ] Archive, mute, pin, mark unread [TEST]
- [ ] New chat and search [TEST]
- [ ] Read out new messages [TEST]
- [x] Send automatically or in bulk [NO] (not building)
- [x] Unofficial libraries [NO] (not building)

### Google Maps

- [ ] Show a place [OK]
- [ ] Search nearby [OK]
- [ ] Directions [OK]
- [ ] Start navigation [OK]
- [ ] Drive, walk, cycle, two-wheeler [OK]
- [ ] Avoid tolls, highways, ferries [OK]
- [ ] Add stops, 3 at most on the phone [OK]
- [ ] Street View [OK]
- [ ] Transit directions [TEST]
- [ ] Satellite and traffic views [TEST]
- [ ] Add a stop or avoid tolls mid-trip [TEST]
- [ ] Save a place [HAND]
- [ ] Share live location [HAND]
- [ ] Download offline maps [HAND]
- [ ] Reviews [HAND]

### Outlook

- [ ] Read [OK]
- [ ] Search [OK]
- [ ] Filter [OK]
- [ ] Summarise [OK]
- [ ] Draft [OK]
- [ ] Reply [OK]
- [ ] Reply all [OK]
- [ ] Forward [OK]
- [ ] Move to a folder [OK]
- [ ] Mark read or unread [OK]
- [ ] Categorise [OK]
- [ ] Set importance [OK]
- [ ] Attachments [OK]
- [ ] Flag for follow-up [TEST]
- [ ] Send, after reading back recipient, subject and body [OK]
- [ ] Delete to Deleted Items, confirmed, never permanently [OK]

### Phone features

- [ ] Alarm with time, days and label [OK]
- [ ] Timer [OK]
- [ ] Show alarms [OK]
- [ ] Add a calendar event [OK]
- [ ] Add or edit a contact [OK]
- [ ] Draft an SMS or email [OK]
- [ ] Open the camera for photo or video [OK]
- [x] Open any app [OK]
- [ ] Open any link [OK]
- [ ] Open any settings page [OK]
- [ ] Call a contact after confirmation [OK]
- [x] Media volume and mute [OK]
- [ ] Torch [OK]
- [ ] Brightness [TEST]
- [ ] Do Not Disturb [TEST]
- [ ] Cancel or snooze an alarm [TEST]
- [ ] Read today's calendar [TEST]
- [ ] Wi-Fi, Bluetooth, mobile data, aeroplane mode, hotspot [HAND]
- [ ] Location, dark mode, battery saver [HAND]
- [x] Android AppFunctions [NO] (not building)
- [x] SMS and call log access [NO] (not building)

### Laptop features

- [x] Open an app [OK]
- [ ] Close an app or window [OK]
- [ ] Switch windows [OK]
- [ ] Minimise, maximise, arrange windows [OK]
- [ ] System volume [OK]
- [ ] Per-app volume [OK]
- [x] Mute [OK]
- [x] Media controls for any player [OK]
- [ ] Any Windows settings page [OK]
- [ ] Brightness, dark mode, night light [TEST]
- [ ] Bluetooth and Wi-Fi [TEST]
- [ ] Find and open files [OK]
- [ ] Rename, move, copy files; create folders [OK]
- [ ] Delete to the Recycle Bin, confirmed [OK]
- [ ] Screenshot [OK]
- [ ] Lock [OK]
- [ ] Shut down, restart, sleep, confirmed [OK]
- [ ] Browser: open a site [OK]
- [ ] Browser: search the web [OK]
- [ ] New, close and reopen tab [OK]
- [ ] Back and refresh [OK]
- [ ] Find on page, zoom, bookmark [OK]
- [ ] Clipboard [TEST]
- [ ] Notes [TEST]
- [ ] Reminders [TEST]
- [x] Type what I dictate [TEST]

### Apps not listed

- [ ] Open it, use its links and media controls if it has any, and be honest about the rest.

## Part C: how to build it

- [ ] C1 Small shared actions (search, open, play, pause, seek, rate, add to list, volume, draft,
      navigate); each app supports what it can
- [ ] C1 The brain combines them for requests nobody planned
- [ ] C1 Meaning, not exact words
- [ ] C1 Context picks the app; the model gets only the relevant actions
- [ ] C1 If one method fails, try the next listed one
- [ ] C1 HAND items open the closest screen and say the one step left
- [ ] C1 "What can you do in YouTube?" answered truthfully from the list
- [ ] C1 Unlisted apps: open, use links and media controls, be honest
- [x] C2 How context works today, capability list, design, sign-ins; approved 2026-12-28
- [ ] C2 Build Part A first, tested with features that already work
- [ ] C2 Then the rest in order, without asking per feature
- [ ] C2 Keep this file current

### C3 Testing

- [ ] 50+ context conversations (54 written: 37 run, 17 held back; see eval-results.md), 3 to 8 turns, every A4 case, app switches, interruptions,
      corrections, expiry, device moves, traps where using context is wrong, voice-style mistakes;
      every turn checked. `voice/tests/conversations/context.jsonl` and `context_unseen.jsonl`
- [ ] 30+ requests per major app (Spotify, YouTube, WhatsApp, Maps, Outlook, phone, laptop):
      short, vague, multi-step. `voice/tests/requests/<app>.jsonl` and `<app>_unseen.jsonl`
- [ ] A third of both unseen until the end
- [ ] Runner against the real model: `voice/tests/evaluate.py`; results in `docs/eval-results.md`
- [ ] Fix by cause, not by sentence; rerun earlier tests after each change
- [ ] A fix in one app is checked in the others
- [ ] Logs checked at the start of every session
- [ ] "Works" only after checking the real result on the real device
- [ ] Phone tests in one batch with exact steps, starting with the WhatsApp example, spoken
- [ ] Final report: context accuracy per turn; unnecessary questions; wrong guesses; per app
      working on laptop, on phone, handed over, not possible, success on unseen. Target 90%;
      if missed, say whether the app, the hardware or the model is the cause

## Rules that stay

AI runs only on the laptop. No accessibility service. Confirm before sending, calling,
commenting, posting, deleting or buying. Never touch payments, banking, passwords or OTPs. Do not
push unless asked. Public repository: no contact names, phone identifiers or log contents.

Ask before adding: phone location; notification access; reading the laptop WhatsApp shortcuts
feature (B3).
