"""What a person asked Sahay to remember across chats. Written only by the person, on a screen.

A note is a preference in their own words: it reaches the model as such, is never evidence the verifier
accepts, and emergency triage does not read it."""

from __future__ import annotations

import secrets
import time
from typing import Any

from ..store.sql import SqlBackend

LIMIT = 10
MAX_CHARS = 200


async def list_for(sql: SqlBackend, user_id: str) -> list[dict[str, Any]]:
    return await sql.fetch(
        "domain", "SELECT note_id AS id, text, created_at FROM memory_notes WHERE user_id=? ORDER BY created_at", (user_id,))


async def add(sql: SqlBackend, user_id: str, text: str) -> str | None:
    """None when the person already has the maximum."""
    if len(await list_for(sql, user_id)) >= LIMIT:
        return None
    note_id = secrets.token_urlsafe(9)
    await sql.execute("domain", "INSERT INTO memory_notes VALUES (?,?,?,?)", (note_id, user_id, text, time.time()))
    return note_id


async def delete(sql: SqlBackend, user_id: str, note_id: str) -> bool:
    return bool(await sql.execute("domain", "DELETE FROM memory_notes WHERE note_id=? AND user_id=?", (note_id, user_id)))
