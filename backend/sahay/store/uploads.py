"""Save the rows a person confirmed from their own upload into their health record."""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Any

from ..health import labs
from ..health.extract import LabValue, Medicine
from .family import _profile_statements
from .sql import SqlBackend, Statement

SOURCE = "Your upload"


def _chartable(row: LabValue) -> str | None:
    """The analyte this value can be charted as; None when the test or unit is not one we convert."""
    key = labs.analyte_from_text(row.test)
    if key is None or row.value is None or not row.unit:
        return None
    try:
        labs.to_canonical(key, row.value, row.unit)
    except ValueError:
        return None
    return key


async def save_confirmed(sql: SqlBackend, account: str, name: str, city: str, doc_id: str,
                         medicines: list[Medicine], results: list[LabValue]) -> dict[str, Any]:
    """Goes to the account holder's own record only. Saving the same document again replaces it."""
    today = date.today().isoformat()
    lab_name = f"{SOURCE} {doc_id[:8]}"
    # med_id is unique across all accounts, and two people can upload the very same file
    prefix = "UP-" + hashlib.sha256(f"{account}|{doc_id}".encode()).hexdigest()[:16]
    statements: list[Statement] = list(await _profile_statements(sql, account, name, city))
    statements.append(("DELETE FROM medications WHERE member_id=? AND med_id LIKE ?", (account, f"{prefix}-%")))
    statements.append(("DELETE FROM lab_results WHERE member_id=? AND lab=?", (account, lab_name)))
    for index, med in enumerate(medicines):
        product = f"{med.name} {med.strength}" if med.strength and med.strength.split()[0] not in med.name else med.name
        statements.append((
            "INSERT INTO medications (med_id, member_id, name, instructions, prescriber, specialty, started_on, status) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (f"{prefix}-{index}", account, product, med.frequency or "not stated", SOURCE, "", today, "active")))
    skipped: list[str] = []
    charted = 0
    for row in results:
        key = _chartable(row)
        if key is None:
            skipped.append(row.test)
            continue
        charted += 1
        statements.append((
            "INSERT INTO lab_results (member_id, analyte, value, unit, lab, collected_on, ref_low, ref_high) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (account, key, row.value, row.unit, lab_name, row.date or today, row.ref_low, row.ref_high)))
    await sql.transaction("domain", statements)
    return {"medicines_saved": len(medicines), "results_saved": charted, "results_not_charted": skipped}
