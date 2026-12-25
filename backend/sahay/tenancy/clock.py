"""Days and periods in India. Clients and their staff are there; a server clock is in UTC."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

INDIA = ZoneInfo("Asia/Kolkata")
READY_HOUR = 7  # a period is reported from 7 in the morning after its last day
Every = Literal["day", "week", "month"]


@dataclass(frozen=True)
class Period:
    first: date
    last: date

    @property
    def start(self) -> float:
        return datetime.combine(self.first, time(), INDIA).timestamp()

    @property
    def end(self) -> float:
        """The first moment after the period."""
        return datetime.combine(self.last + timedelta(days=1), time(), INDIA).timestamp()

    def before(self, every: Every) -> Period:
        return ending(every, self.first)

    def text(self) -> str:
        return f"{self.first:%d %b %Y}" if self.first == self.last else f"{self.first:%d %b %Y} to {self.last:%d %b %Y}"


def now_india() -> datetime:
    return datetime.now(INDIA)


def today_text() -> str:
    return now_india().strftime("%A, %d %B %Y, %H:%M (Asia/Kolkata)")


def ending(every: Every, day: date) -> Period:
    """The last whole day, week (Monday to Sunday) or month that ended before this day."""
    if every == "day":
        return Period(day - timedelta(days=1), day - timedelta(days=1))
    if every == "week":
        last = day - timedelta(days=day.weekday() + 1)
        return Period(last - timedelta(days=6), last)
    last = day.replace(day=1) - timedelta(days=1)
    return Period(last.replace(day=1), last)


def last_complete(every: Every, now: datetime | None = None) -> Period:
    local = (now or now_india()).astimezone(INDIA)
    return ending(every, (local - timedelta(hours=READY_HOUR)).date())
