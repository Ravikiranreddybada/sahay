"""Booking in normal words. A model may leave the slot numbers out of its answer, and a person may say "book that one".

Both ended in "I cannot book". The numbers now come from the search result, not from the model. The rule stays:
a booking needs one exact slot chosen by the person, and then a yes.
"""

from __future__ import annotations

import re
from typing import Any

SEARCH = "search_doctor_slots"
MOST = 4
SLOT = re.compile(r"\bS-\d{3,5}\b")
_VAGUE = re.compile(
    r"(?:(?:yes|yeah|yep|ok|okay|sure|please|and|then|great|haan|can you|could you|i want to|i(?:'d| would) like to)[,.! ]+)*"
    r"(?:book|reserve|take|confirm) (?:it|(?:that|this|the (?:first|second|third|last|earliest|soonest))(?: (?:one|slot|time|appointment))?)"
    r"(?: for me)?(?:,? please)?[?.! ]*", re.I)


def show_slots(draft: dict[str, Any], results: list[dict[str, Any]]) -> dict[str, Any]:
    """The same draft, with the open times when the answer has none that can be chosen."""
    found = [r["result"].get("slots") for r in results if r["tool"] == SEARCH and r.get("result")]
    slots: list[dict[str, Any]] = next((s for s in reversed(found) if s), [])[:MOST]
    if not slots or draft.get("abstained") or SLOT.search(draft.get("answer", "")):
        return draft
    times = "; ".join(f"{s['slot_id']} {s['doctor']} {s['time']}" for s in slots)
    ref = f"tool:{SEARCH}"
    return {**draft, "answer": f"{draft['answer']}\nOpen times: {times} [{ref}]. To book, choose one.",
            "citations": [*dict.fromkeys([*draft.get("citations", []), ref])]}


def ask_which(query: str, messages: list[dict[str, Any]]) -> str | None:
    """The question to ask when a person says "book it" right after a list of times. None for every other message."""
    if not _VAGUE.fullmatch(query.strip()):
        return None
    last = next((m["content"] for m in reversed(messages) if m["role"] == "assistant"), "")
    offered = list(dict.fromkeys(SLOT.findall(last)))
    return f"Which time do you want: {', '.join(offered)}? Reply with “Book slot” and its number." if offered else None
