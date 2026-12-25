"""Work that runs by itself: an organisation report by e-mail, or a staff member's own question to their apps.

A period is done once: `done_day` moves only after the work, and each e-mail has a key made of the schedule, the period
and the person, so a second worker or a restart cannot send it again. The rights are read again on every run.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any, Literal, cast

from ..channels.email import org_report_ready
from ..connections import app_assistant
from ..reports import organisation
from ..store.sql import SqlBackend
from ..store.tenant import every_org, org_scope
from . import live, people
from .clock import Every, Period, last_complete

log = logging.getLogger("sahay.schedules")
MAX_FOR_ONE = 5
MAX_TRIES = 3
LEASE_S = 600.0
_COLUMNS = "schedule_id, org_id, kind, every, who, question, answer, created_by, created_at, done_day, ran_at, tries"


@dataclass(frozen=True)
class Schedule:
    schedule_id: str
    org_id: str
    kind: str
    every: Every
    who: str
    question: str
    answer: str
    created_by: str
    created_at: float
    done_day: str
    ran_at: float | None
    tries: int


class TooMany(Exception):
    pass


def _from(row: dict[str, Any]) -> Schedule:
    return Schedule(**{**row, "every": cast(Every, row["every"])})


async def add(sql: SqlBackend, vault: Any, *, org_id: str, sub: str, kind: Literal["report", "question"], every: Every, who: str = "me",
              question: str = "") -> str:
    """The first run is for the next period that ends, not for one that is already over."""
    if len(await mine(sql, org_id, sub, kind)) >= MAX_FOR_ONE:
        raise TooMany
    schedule_id = "SC-" + uuid.uuid4().hex[:12]
    await sql.execute("domain", "INSERT INTO schedules (schedule_id, org_id, kind, every, who, question, created_by, created_at, done_day) "
                      "VALUES (?,?,?,?,?,?,?,?,?)",
                      (schedule_id, org_id, kind, every, who, vault.seal(org_id, schedule_id, question) if question else "", sub, time.time(),
                       last_complete(every).first.isoformat()))
    return schedule_id


async def mine(sql: SqlBackend, org_id: str, sub: str, kind: str) -> list[Schedule]:
    rows = await sql.fetch("domain", f"SELECT {_COLUMNS} FROM schedules WHERE org_id=? AND created_by=? AND kind=? ORDER BY created_at", (org_id, sub, kind))
    return [_from(r) for r in rows]


async def remove(sql: SqlBackend, org_id: str, sub: str, schedule_id: str) -> bool:
    return bool(await sql.execute("domain", "DELETE FROM schedules WHERE org_id=? AND created_by=? AND schedule_id=?", (org_id, sub, schedule_id)))


async def run_due(deps: Any, email: Any, settings: Any) -> int:
    """Run everything that is due now, one after the other. A failure of one never stops the next."""
    with every_org():
        found = [_from(r) for r in await deps.sql.fetch("domain", f"SELECT {_COLUMNS} FROM schedules ORDER BY created_at", ())]
    ran = 0
    for schedule in found:
        period = last_complete(schedule.every)
        if schedule.done_day >= period.first.isoformat():
            continue
        with org_scope(schedule.org_id):
            try:
                # A task of its own: the client's AI provider is chosen in the context and must not stay for the next client.
                ran += await asyncio.create_task(_run(deps, email, settings, schedule, period))
            except Exception as exc:  # noqa: BLE001 - tried again after the lease, at most three times
                log.error("schedule %s failed: %s", schedule.schedule_id, type(exc).__name__)
    return ran


async def _run(deps: Any, email: Any, settings: Any, schedule: Schedule, period: Period) -> bool:
    sql: SqlBackend = deps.sql
    now = time.time()
    if not await sql.execute("domain", "UPDATE schedules SET ran_at=?, tries=tries+1 WHERE schedule_id=? AND done_day=? AND (tries=0 OR ran_at < ?)",
                             (now, schedule.schedule_id, schedule.done_day, now - LEASE_S)):
        return False  # another worker has it
    person = await people.find(sql, schedule.created_by)
    allowed = ("owner", "admin") if schedule.kind == "report" else people.STAFF
    if person is None or person.org_id != schedule.org_id or person.role not in allowed:
        await sql.execute("domain", "DELETE FROM schedules WHERE schedule_id=?", (schedule.schedule_id,))
        return False
    answer = ""
    try:
        if schedule.kind == "report":
            await _report(deps, email, settings, schedule, period, person)
        else:
            answer = await _question(deps, schedule)
    except Exception as exc:
        if schedule.tries + 1 < MAX_TRIES:
            raise
        log.error("schedule %s gave up for this period: %s", schedule.schedule_id, type(exc).__name__)
    await sql.execute("domain", "UPDATE schedules SET done_day=?, tries=0, answer=? WHERE schedule_id=?",
                      (period.first.isoformat(), answer or schedule.answer, schedule.schedule_id))
    return True


async def _report(deps: Any, email: Any, settings: Any, schedule: Schedule, period: Period, person: people.Person) -> None:
    org = await live.get(deps.sql, schedule.org_id)
    assert org is not None  # `find` joins the organisation
    body = await organisation.build(deps, schedule.org_id, org.name, schedule.every, period, settings.retention_traces_days)
    await organisation.save(deps.sql, schedule.org_id, schedule.created_by, body)
    readers = [person] if schedule.who == "me" else [x for x in await people.everyone(deps.sql, schedule.org_id) if x.role in ("owner", "admin")]
    letter = org_report_ready(org.name, period.text(), f"{settings.web_public_url.rstrip('/')}/workspace?view=orgreport")
    for reader in readers:
        await email.send(reader.email, letter, kind="org_report", user_id=reader.sub,
                         dedupe_key=f"orgreport:{schedule.schedule_id}:{period.first}:{reader.person_id}")


async def _question(deps: Any, schedule: Schedule) -> str:
    """Only reads. The tools that send are not offered: nobody is there to say yes."""
    vault = deps.clients.vault
    question = vault.open(schedule.org_id, schedule.schedule_id, schedule.question)
    try:
        said = (await app_assistant.ask(deps, schedule.org_id, schedule.created_by, question, [], may_prepare=False))["answer"]
    except app_assistant.NotReady as exc:
        said = str(exc)
    return str(vault.seal(schedule.org_id, f"{schedule.schedule_id}:answer", said))
