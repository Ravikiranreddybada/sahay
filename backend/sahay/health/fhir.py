"""FHIR R4 export of a person's own records, and import of medicines and lab values for review.

Import is plain parsing, no model: the rows are shown to the person and saved only when they confirm.
Names and values are carried as text; no terminology codes are claimed, because Sahay stores none."""

from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from ..store.sql import SqlBackend
from .extract import Extraction, LabValue, Medicine


def _entry(resource: dict[str, Any]) -> dict[str, Any]:
    return {"fullUrl": f"urn:sahay:{resource['resourceType']}/{resource['id']}", "resource": resource}


def _subject(patient_id: str) -> dict[str, str]:
    return {"reference": f"urn:sahay:Patient/{patient_id}"}


async def export_bundle(sql: SqlBackend, user_id: str) -> dict[str, Any]:
    """The account holder and their children. Relatives' records belong to the relatives."""
    async def rows(query: str) -> list[dict[str, Any]]:
        return await sql.fetch("domain", query, (user_id,))

    name = await rows("SELECT name FROM users WHERE user_id=?")
    resources: list[dict[str, Any]] = [{"resourceType": "Patient", "id": "self",
                                        **({"name": [{"text": name[0]["name"]}]} if name else {})}]
    for i, m in enumerate(await rows("SELECT name, instructions, started_on, status FROM medications "
                                     "WHERE member_id=? ORDER BY started_on, name")):
        resources.append({
            "resourceType": "MedicationStatement", "id": f"med-{i}",
            "status": "active" if m["status"] == "active" else "stopped",
            "medicationCodeableConcept": {"text": m["name"]}, "subject": _subject("self"),
            **({"effectiveDateTime": m["started_on"]} if m["started_on"] else {}),
            **({"dosage": [{"text": m["instructions"]}]} if m["instructions"] else {})})
    for i, r in enumerate(await rows("SELECT analyte, value, unit, collected_on, ref_low, ref_high FROM lab_results "
                                     "WHERE member_id=? ORDER BY collected_on, analyte")):
        limits = {k: {"value": r[f"ref_{k}"], "unit": r["unit"]} for k in ("low", "high") if r[f"ref_{k}"] is not None}
        resources.append({
            "resourceType": "Observation", "id": f"lab-{i}", "status": "final", "code": {"text": r["analyte"]},
            "subject": _subject("self"), "effectiveDateTime": r["collected_on"],
            "valueQuantity": {"value": r["value"], **({"unit": r["unit"]} if r["unit"] else {})},
            **({"referenceRange": [limits]} if limits else {})})
    children = await rows("SELECT child_id, name, dob FROM children WHERE user_id=? ORDER BY child_id")
    for child in children:
        resources.append({"resourceType": "Patient", "id": child["child_id"], "name": [{"text": child["name"]}],
                          **({"birthDate": child["dob"]} if child["dob"] else {})})
    for i, d in enumerate(await rows("SELECT d.child_id, d.vaccine, d.given_on FROM vaccine_doses d JOIN children c "
                                     "ON c.child_id=d.child_id WHERE c.user_id=? AND d.given_on IS NOT NULL "
                                     "ORDER BY d.given_on, d.vaccine")):
        resources.append({"resourceType": "Immunization", "id": f"imm-{i}", "status": "completed",
                          "vaccineCode": {"text": d["vaccine"]}, "patient": _subject(d["child_id"]),
                          "occurrenceDateTime": d["given_on"]})
    return {"resourceType": "Bundle", "type": "collection", "entry": [_entry(r) for r in resources]}


def is_bundle(data: bytes) -> bool:
    return data.lstrip()[:1] == b"{" and b'"Bundle"' in data


def _text(concept: Any) -> str:
    concept = concept if isinstance(concept, dict) else {}
    coding = next((c for c in concept.get("coding") or [] if isinstance(c, dict) and c.get("display")), {})
    return str(concept.get("text") or coding.get("display") or "").strip()


def _first(value: Any) -> dict[str, Any]:
    return value[0] if isinstance(value, list) and value and isinstance(value[0], dict) else {}


def parse_bundle(data: bytes) -> Extraction:
    """Current medicines and numeric lab values. Anything else in the bundle is left out."""
    try:
        bundle = json.loads(data)
        entries = bundle["entry"]
        assert bundle["resourceType"] == "Bundle" and isinstance(entries, list)
    except (ValueError, KeyError, TypeError, AssertionError, RecursionError) as exc:
        raise ValueError("This is not a FHIR bundle.") from exc
    medicines: list[Medicine] = []
    results: list[LabValue] = []
    for entry in entries:
        r = entry.get("resource") if isinstance(entry, dict) else None
        if not isinstance(r, dict):
            continue
        try:
            if r.get("resourceType") in ("MedicationStatement", "MedicationRequest"):
                name = _text(r.get("medicationCodeableConcept"))
                if name and r.get("status") not in ("stopped", "cancelled", "entered-in-error", "not-taken"):
                    dose = _first(r.get("dosage") or r.get("dosageInstruction")).get("text")
                    medicines.append(Medicine(name=name[:80], strength=None, frequency=str(dose)[:120] if dose else None))
            elif r.get("resourceType") == "Observation" and r.get("status") != "entered-in-error":
                quantity = r.get("valueQuantity")
                if _text(r.get("code")) and isinstance(quantity, dict):
                    limits = _first(r.get("referenceRange"))
                    unit = quantity.get("unit") or quantity.get("code")
                    day = str(r.get("effectiveDateTime") or "")[:10]
                    results.append(LabValue(
                        test=_text(r["code"])[:80], value=quantity.get("value"), unit=str(unit)[:20] if unit else None,
                        ref_low=(limits.get("low") or {}).get("value"), ref_high=(limits.get("high") or {}).get("value"),
                        date=day if len(day) == 10 else None))
        except (ValidationError, AttributeError, TypeError):
            continue  # one malformed resource does not spoil the rest
    medicines, results = medicines[:30], results[:40]
    if not medicines and not results:
        raise ValueError("The bundle holds no current medicines or lab values.")
    return Extraction(kind="prescription" if medicines else "lab_report", medicines=medicines, results=results)
