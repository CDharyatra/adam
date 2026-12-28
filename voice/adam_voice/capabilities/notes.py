"""Notes. A forgotten note is kept aside, never erased."""

from __future__ import annotations

from ..tools import Action, Capability, Said, Status
from .matching import matching


def capabilities(context) -> list[Capability]:
    store = context.store

    def saved(text: str) -> bool:
        return any(note == text for _, note in store.notes())

    def remember(text: str) -> str | Action:
        note = text.strip()
        if not note:
            return Said("What should I remember?", ok=False)
        return Action("note", lambda: store.add_note(note), "I'll remember that.",
                      "I couldn't check that the note was saved.",
                      verify=lambda: Status.DONE if saved(note) else Status.FAILED, content=note)

    def recall_notes() -> str:
        notes = [text for _, text in store.notes()]
        return f"You asked me to remember: {' '.join(notes)}" if notes else "You have no notes."

    def forget_note(about: str) -> str | Action:
        found = matching(store.notes(), about, lambda n: n[1])
        if not found:
            return Said("I don't have a note like that.", ok=False)
        if len(found) > 1:
            return Said(f"Which note? {' Or: '.join(text for _, text in found)}", ok=False)
        note_id, note = found[0]
        return Action("note", lambda: store.remove_note(note_id), "Deleted.",
                      "I couldn't check that it was deleted.",
                      verify=lambda: Status.FAILED if any(i == note_id for i, _ in store.notes())
                      else Status.DONE,
                      content=note, question=f"Delete the note: {note.rstrip('.')}?")

    text = {"type": "string"}
    return [
        Capability("remember", "Save a note the user wants kept.", remember, {"text": text},
                   ("text",), verbs=r"\b(remember|note|save|keep|forget|memori[sz]e)\b",
                   ask=lambda a: f'save the note "{a["text"].strip().rstrip(".")}"'),
        Capability("recall_notes", "Read back the saved notes.", recall_notes),
        Capability("forget_note", "Delete a saved note.", forget_note, {"about": text}, ("about",)),
    ]
