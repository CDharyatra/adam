# Context: how Adam works out what you mean

Status: **waiting for approval**. Nothing here is built.

## How context works today

| Kept | Where | Limit |
|---|---|---|
| The last 8 things you said, with replies and actions | `responder.py`, shared through `data/history.json` | 30 minutes |
| The last app opened or searched, and on which device | `Request.memory["subject"]`, in the server's memory | Lost on restart; not shared between laptop and phone |
| One yes/no question | `Responder._pending` | 20 seconds; anything but yes or no drops it |
| Route and place choices | `maps.py`, per device | Until restart |

There is no unfinished task, no question for a missing detail, no record of people or results,
and no way to repeat or undo. Commands matched by pattern ignore history altogether.

## Why the WhatsApp example fails

Real model, 2026-12-28, phone actions simulated:

| Said | Adam did |
|---|---|
| "Open WhatsApp." | Opened it |
| "Send a message to Deepika." | "I can't send WhatsApp message yet." |
| "I'll be 10 minutes late." | Set a reminder: "I'll remind you to late for meeting in 10 minutes." |

1. **The feature does not exist.** Nothing can open a chat or prefill a message.
2. **Nothing would remember the question.** A missing detail is never recorded, so the next
   sentence is read as a new command. That is how the message became a reminder.

Also seen: "play the second one" ran "what's playing" (no list of results is kept), and
"actually, message her instead" was refused.

## Approaches

| | Approach | Trade-off |
|---|---|---|
| A | Give the model more history and let it decide | Little code. The 4B model already got the example wrong, and mistakes cannot be traced |
| B | Rules for every follow-up | Predictable, but only covers sentences someone thought of |
| **C (chosen)** | Code keeps a structured record and handles the certain cases; the model is shown a short summary of it and only the relevant actions | More code, but traceable and testable |

## Design

**One record** (`context.py`), saved on the laptop, shared by laptop voice and every phone:
active app and device; unfinished task (action, filled, missing); Adam's last question; last
person, place, video, song, mail, file, alarm, event; last list of results; last actions with
their outcome and how to undo them. Updated from what actually happened. Each entry has a time.

**Actions declare their details.** For example `message(app, person, text)`, each with the
question to ask when it is missing. The code asks, not the model.

**Each sentence is read in this order:**
1. "New conversation", "forget that", "leave it", "cancel".
2. Anything said explicitly (app, person, device) wins.
3. An answer to the open question: yes/no, "the first one", or the text of a message taken
   word for word. A question in between ("what's the time?") is answered, then Adam returns:
   "So, what should I tell Deepika?"
4. Corrections ("no, the other one") change one filled detail and keep the rest.
5. Otherwise the model, given the record and only the actions that fit the active app or the
   words. An app that cannot do the request is not forced on it.
6. Still unclear: one short question.

**Expiry** (in `config.toml`): a question 2 minutes; active app 10 minutes or until you switch;
people and things until the conversation ends (30 minutes of silence, or "new conversation").
After a long gap Adam asks "Still want to message Deepika?".

**Safety.** Before calling, sending or deleting, Adam says the full name and the app. "Yes"
counts only for the latest, unexpired question. Assumptions are said aloud ("Searching YouTube
for lo-fi beats"). Text from messages and pages never becomes an instruction. Each turn logs
which context was used.

**Seeing the screen.** On the laptop, check which window is in front. On the phone, Adam knows
only what it opened itself, so it asks when that is old.

**Message text** is kept only while the task is open. It is removed from the conversation and
action logs, which replaces the earlier decision to log message text.

**Names.** Match by sound (Deepika, Dipika, Dipeeka). Whether the speech model accepts contact names
as hints is untested; if not, correct the transcript afterwards. Several matches: ask, remember
the choice, let it be changed. Country code from the phone's own region; never guess a number.

**Contacts on the laptop.** To hint the speech model and to open WhatsApp chats from the laptop,
the phone sends contact names and numbers to the laptop over the encrypted link. Kept only
there, deletable. **This is new: today numbers never leave the phone.**

**Mixed language is a gap.** The speech model is English only, so "Deepika ko message bhejo"
cannot be recognised by voice. A multilingual local model has to be found and measured first
(accuracy, speed, size, licence). Typed Hinglish can be handled without it.

## Order of building

1. Fix what is already broken: phone timers, phone map links.
2. The record, the question for a missing detail, cancel, expiry, logging.
3. WhatsApp open chat and prefill, moved up because the example needs it.
4. Follow-ups, corrections, repeat and undo, moving between devices.
5. The 50 conversations, one third held back until the end. The same author writes both sets,
   so "unseen" is weaker than sentences from the owner would be.

## What is needed from the owner

**Sign-ins and keys** (all free; not needed for Part A):

| For | What |
|---|---|
| Finding and playing exact YouTube videos | A YouTube Data API key from a Google Cloud project |
| Like, subscribe, playlists, comments | Google sign-in (same project, `youtube.force-ssl`). While the project is in testing, the sign-in expires every 7 days |
| Outlook | An app registration and Microsoft sign-in: `Mail.ReadWrite`, `Mail.Send`, `User.Read`, `offline_access` |
| Spotify | Nothing |

**Phone permissions**, each asked when first needed:

| Permission | For |
|---|---|
| Contacts (already declared) | Calls, WhatsApp, and now sending contacts to the laptop |
| Calendar (read) | "What's on today?" |
| Notification access | Titles of what is playing, confirming next/previous, reading messages. Asked separately before building |
| Do Not Disturb access, modify system settings | Those two controls only |

Alarms, torch, volume, camera, and new contacts or events need no prompt. The laptop needs no
new permission.
