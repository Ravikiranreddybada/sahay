"""The day in India. Clients and their staff are there; a server clock is in UTC."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

INDIA = ZoneInfo("Asia/Kolkata")


def now_india() -> datetime:
    return datetime.now(INDIA)


def today_text() -> str:
    return now_india().strftime("%A, %d %B %Y, %H:%M (Asia/Kolkata)")
