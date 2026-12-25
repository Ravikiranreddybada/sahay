"""A person asks what they just asked for. The answer is in the conversation, so it is quoted and not generated."""

from __future__ import annotations

import re
from typing import Any

_ASKED = re.compile(
    r"(?:what|which thing) (?:did|have) i (?:just |last )?(?:ask(?:ed)?|request(?:ed)?|t(?:ell|old))(?: you)?(?: (?:to do|for|about))?(?: just now| last)?[?.! ]*"
    r"|what was my (?:last|previous) (?:question|request|message)[?.! ]*"
    r"|(?:maine|meine) (?:abhi )?kya (?:pucha|poocha|bola|kaha)(?: tha)?[?.! ]*", re.I)
MAX_QUOTE = 300


def last_request(query: str, messages: list[dict[str, Any]]) -> str | None:
    """The reply to a question about the person's own last message, or None when it is another question."""
    if not _ASKED.fullmatch(query.strip()):
        return None
    asked = next((i for i in range(len(messages) - 1, -1, -1) if messages[i]["role"] == "user"), None)
    if asked is None:
        return "This is your first message in this chat."
    reply = next((m["content"] for m in messages[asked + 1:] if m["role"] == "assistant"), "")
    said = f"You asked: “{messages[asked]['content'][:MAX_QUOTE]}”"
    return f"{said}\n\nMy reply was: “{reply[:MAX_QUOTE].rstrip()}{'…' if len(reply) > MAX_QUOTE else ''}”" if reply else said
