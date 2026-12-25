"""Two questions in one message. The part that a record answers must not hide the part that a document answers."""

from __future__ import annotations

import re

from ..llm.offline_llm import needs_live_data, score_intents

_BREAK = re.compile(r"(?:(?<=[.!?])\s+|,?\s+)(?:and also|also|and one more thing)[, ]+|(?<=\?)\s+", re.I)
_SHORTEST = 3  # words: "Thanks!" is not a question
_QUESTION = re.compile(r"\?|^(?:and |then )*(?:what|which|where|when|who|how|is|are|do|does|can|could|will|tell me|explain|show)\b", re.I)


def parts_of(query: str) -> list[str]:
    """The questions in a message, or the whole message when there is only one."""
    found = [p.strip(" ,") for p in _BREAK.split(query) if p and len(p.split()) >= _SHORTEST]
    return found if len(found) > 1 and any(_QUESTION.search(p) for p in found[1:]) else [query]


def left_over(query: str, intent: str) -> str | None:
    """The first part that has nothing to do with the record that was read. It is a question for the documents."""
    parts = parts_of(query)
    if len(parts) < 2:
        return None
    return next((p for p in parts if _QUESTION.search(p) and not score_intents(p).get(intent) and not needs_live_data(p, {})), None)
