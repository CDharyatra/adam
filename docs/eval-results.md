# Test results

Real model on the laptop, **simulated phone**. Typed words, so speech recognition is not tested,
and nothing here counts as working on a real device.

## Context conversations (`voice/tests/conversations/context.jsonl`)

| Date | Turns right | Conversations right all through |
|---|---|---|
| 2026-12-28, first run | 99 of 127 | 19 of 37 |
| 2026-12-28, after fixes | 126 of 127, then the one expectation was out of date | 36 of 37 |

These are the conversations the fixes were made against, so the second figure says they are
fixed, not how Adam does on new sentences. The 17 in `context_unseen.jsonl` have not been run;
they are for the end. One author wrote both sets, so they are weaker than the owner's own words.

Still to add: feature requests per app, and conversations for result lists, "the first two",
being cut off mid-reply, and remembered usual choices, which are not built.
