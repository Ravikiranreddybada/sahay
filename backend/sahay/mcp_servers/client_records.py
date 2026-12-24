"""Records of a live client's patient, read from the client's own systems for one tool call.

The hub sends the organisation as request metadata. This module finds the patient that belongs to the
caller, opens the client's connection, and gives the health tools the same row shapes as the demo tables.
A failed read is an error that says so. It is never an empty list.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlsplit

from mcp.server.mcpserver.exceptions import ToolError

from ..config import get_settings
from ..connections.fhir import FhirServer, Found, india_now, system_id
from ..connections.medicines import SOURCES, NoMedicineSource
from ..connections.outbound import OutboundError, outbound
from ..connections.store import COLUMNS, Connection, from_row
from ..connections.vault import Vault, VaultError
from ..health.fhir_rows import appointment_rows, lab_rows, medicine_rows
from ..store.tenant import current_org
from ..tenancy.live import is_live

log = logging.getLogger("sahay.connections")
CALL_S = 8.0  # one tool call, all requests together; the hub waits a little longer
MEDICINES_S = 5.0
NOT_LINKED = "There are no health records on this account yet. Ask the hospital to connect your record."
NO_SYSTEM = "The hospital record system is not connected, so nothing was read."
NO_ANSWER = "The hospital record system did not answer, so nothing was read. Please try again later."
OWN_ONLY = "Only your own record is available here."
SAID = frozenset({NOT_LINKED, NO_SYSTEM, NO_ANSWER, OWN_ONLY})  # fixed text that a patient may see


class Rows(Protocol):
    def q(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]: ...


def live_org() -> str | None:
    org = current_org()
    return org if org and is_live(org) else None


@dataclass(frozen=True)
class LivePatient:
    patient_id: str
    name: str
    record_ref: str
    system_id: str


def person(store: Rows, org: str, user_id: str) -> dict[str, Any] | None:
    """The signed-in person, by the id of the sign-in."""
    rows = store.q("SELECT role, name, patient_id FROM org_people WHERE org_id=? AND sub=?", (org, user_id))
    return rows[0] if rows else None


def patient(store: Rows, org: str, user_id: str) -> LivePatient:
    """A patient reads the record that staff linked to the sign-in. A staff report names the patient itself:
    the report route has checked the role and written the access record before it calls a tool."""
    who = person(store, org, user_id)
    if who is not None and (who["role"] != "patient" or not who["patient_id"]):
        raise ToolError(NOT_LINKED)
    rows = store.q("SELECT patient_id, name, record_ref, system_id FROM org_patients WHERE org_id=? AND patient_id=?",
                   (org, who["patient_id"] if who else user_id))
    if not rows:
        raise ToolError(NOT_LINKED)
    return LivePatient(**rows[0])


def _active(store: Rows, org: str, kind: str) -> tuple[Connection, str] | None:
    rows = store.q(f"SELECT {COLUMNS} FROM org_connections WHERE org_id=? AND kind=? AND enabled=1", (org, kind))
    if not rows:
        return None
    conn = from_row(rows[0])
    try:
        return conn, Vault.from_settings(get_settings()).open(org, conn.connection_id, conn.sealed) if conn.sealed else ""
    except VaultError as exc:
        log.error("connection %s: %s", conn.connection_id, exc)
        return None


def medicine_source(store: Rows, org: str) -> Any:
    found = _active(store, org, "medicines")
    if found is None:
        return NoMedicineSource()
    conn, secret = found
    return SOURCES[conn.provider](conn, secret, outbound(), time.monotonic() + MEDICINES_S)


class ClientRecords:
    """The records of one patient at one client. Remembers when each part was read and if it was complete."""

    def __init__(self, store: Rows, org: str, who: LivePatient) -> None:
        self._who = who
        found = _active(store, org, "records")
        if found is None or system_id(found[0]) != who.system_id:
            raise ToolError(NO_SYSTEM)
        self._server = FhirServer(found[0], found[1], outbound(), time.monotonic() + CALL_S)
        self._reads: list[Found] = []

    def _read(self, ask: Callable[[str], Found]) -> list[dict[str, Any]]:
        try:
            found = ask(self._who.record_ref)
        except OutboundError as exc:
            log.warning("records of connection %s failed: %s", self._server.conn.connection_id, exc.kind)
            raise ToolError(NO_ANSWER) from None
        self._reads.append(found)
        return found.resources

    def medicines(self) -> tuple[list[dict[str, Any]], list[str]]:
        return medicine_rows(self._read(self._server.medicines))

    def labs(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        return lab_rows(self._read(self._server.labs))

    def appointments(self) -> list[dict[str, Any]]:
        return appointment_rows(self._read(self._server.appointments))

    def source(self) -> dict[str, Any]:
        """Goes with every answer: which system, when, and whether it gave everything."""
        return {"record_source": {"system": urlsplit(self._server.base).hostname,
                                  "read_at": min((f.read_at for f in self._reads), default=india_now()),
                                  "complete": all(f.complete for f in self._reads)}}
