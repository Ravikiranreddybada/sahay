"""One open time or one appointment, written the same way in every answer and channel."""

from __future__ import annotations

from datetime import datetime
from typing import Any

SHOWN_SLOTS = 3
_MODE = {"in_clinic": "in clinic", "video": "by video"}


def when(time: Any) -> str:
    """ "2026-12-26 10:00" as "Sat 26 Dec, 10:00". Anything else stays as the record has it."""
    try:
        at = datetime.strptime(str(time)[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return str(time)
    return f"{at:%a} {at.day} {at:%b, %H:%M}"


def slot_line(item: dict[str, Any]) -> str:
    parts = [item["doctor"], when(item["time"]), _MODE.get(item.get("mode") or "", ""), f"₹{item['fee']}" if item.get("fee") else ""]
    return f"- {', '.join(p for p in parts if p)} ({item.get('booking_id') or item['slot_id']})"
