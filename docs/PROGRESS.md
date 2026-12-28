# Progress: start here in a new session

First, check `voice/data/conversations.jsonl`, `unsupported.jsonl` and `voice_timings.jsonl`
for failed, misunderstood or unsupported requests, and fix them by cause.

## Now

1. **Voice on the phone: not finished.** On the real phone:

   | Test | Result |
   |---|---|
   | 1. "Seven times six" style question, answer heard | passed 2026-12-27, 1.3 s |
   | 2. Open YouTube, then search, without tapping | not run |
   | 3. Interrupt a long answer | not run |
   | 4. Pause mid-sentence | not run |
   | 5. Call a contact, answer "no" | not run |
   | 6. Repeat 1 and 2 with Bluetooth, and with music | not run |
   | 7. Wi-Fi off and on mid-sentence | not run |
   | 8. Laptop, then phone, then laptop | not run |

   Response times that session: 1.3, 1.5, 1.6, 2.9, 3.7 s (target 1.5 s).
   Open: "JSNA research" was heard (actual words unknown), tried as a YouTube search and
   answered "I can't do that yet"; garbled speech should get a question instead.
   Indian English and names: not measured.

2. **Context (Part A): design in [context-design.md](context-design.md), waiting for approval.**

## Standing instructions

- After approval, build without asking about each feature, in this order: context, media,
  YouTube, phone features, laptop features, Maps, Outlook, WhatsApp, Spotify. Stop only for a
  new permission, a cost, or a real design decision; carry on with whatever is not blocked.
- Status of every feature: [capabilities.md](capabilities.md). Mark "works" only after checking
  the result on the real device. Phone tests go to the owner in one batch, spoken.
- Tests: 50+ conversations of 3 to 8 turns, and 30+ requests per major app; a third unseen.
  Target 90%. Report wrong guesses separately from unnecessary questions.
- AI runs only on the laptop. No accessibility service. Confirm before sending, calling,
  commenting, posting, deleting or buying. Never touch payments, banking, passwords or OTPs.
- Commit each part. Do not push unless asked. The repository is public: no contact names,
  phone identifiers or log contents in committed files.
