"""What the public demo does while nobody is using it.

Free hosting has two monthly limits. Render sleeps after 15 quiet minutes and shares 750 instance hours between
every free service in the workspace, so the demo is kept awake only in the daytime. Neon gives 100 compute hours
and sleeps after 5 quiet minutes, so an idle server must leave the database alone.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx

log = logging.getLogger("sahay.idle")

IST = ZoneInfo("Asia/Kolkata")  # the people who open the demo are in India
PING_EVERY_S = 600  # under Render's 15 minutes, with room for one failed ping
QUIET_MAINTENANCE_S = 3600.0
PROBE_PATHS = frozenset({"/healthz", "/metrics"})


def note_visit(state: Any, path: str, now: float) -> None:
    """Remember the last request that was not a health probe."""
    if path not in PROBE_PATHS:
        state.last_visit = now


def maintenance_due(now: float, last_visit: float, last_run: float) -> bool:
    """Each pass while people are here; once an hour while they are not, so the database can sleep."""
    return last_visit >= last_run or now - last_run >= QUIET_MAINTENANCE_S


def in_hours(now: datetime, start_hour: int, end_hour: int) -> bool:
    return start_hour <= now.astimezone(IST).hour < end_hour


async def keep_awake(url: str, start_hour: int, end_hour: int, *, every_s: float = PING_EVERY_S,
                     client: httpx.AsyncClient | None = None) -> None:
    """Call this service at its public address in the daytime. ``/healthz`` does not touch the database."""
    async with client or httpx.AsyncClient(timeout=30) as http:
        while True:
            await asyncio.sleep(every_s)
            if not in_hours(datetime.now(IST), start_hour, end_hour):
                continue
            try:
                (await http.get(f"{url.rstrip('/')}/healthz")).raise_for_status()
            except httpx.HTTPError as exc:
                log.warning("keep-awake ping failed: %s", type(exc).__name__)
