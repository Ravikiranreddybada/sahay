"""Outbound prompt minimization, held disabled until the transfer decision is approved."""

from __future__ import annotations

from typing import Any

from .pii import redact


def minimize_messages(messages: list[dict[str, Any]], *, enabled: bool) -> list[dict[str, Any]]:
    """Copy provider messages while replacing direct identifiers when policy enables it."""
    if not enabled:
        return messages
    sanitized: list[dict[str, Any]] = []
    for message in messages:
        item = dict(message)
        content = item.get("content")
        if isinstance(content, str):
            item["content"] = redact(content).text
        elif isinstance(content, list):
            item["content"] = [
                {**part, "text": redact(part["text"]).text}
                if isinstance(part, dict) and isinstance(part.get("text"), str) else part
                for part in content
            ]
        sanitized.append(item)
    return sanitized
