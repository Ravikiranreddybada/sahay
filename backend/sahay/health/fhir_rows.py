"""Turns FHIR R4 resources of one patient into the rows that the health tools already read.

Pure functions, no network. A record that cannot be read safely is never dropped in silence: it goes to
``other`` as it was written, or the answer says that the list is not complete.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from . import labs
from .fhir import _first, _text

Row = dict[str, Any]
NOT_RECORDED = "not recorded"
NO_NAME = "A medicine without a readable name"
LOINC = "http://loinc.org"
INDIA = timezone(timedelta(hours=5, minutes=30))
# Only codes that measure the same thing as our entry. Text is not used: "glucose" does not mean "fasting glucose".
ANALYTE_CODES = {
    "4548-4": "hba1c", "17856-6": "hba1c", "59261-8": "hba1c",
    "13457-7": "ldl", "18262-6": "ldl", "2089-1": "ldl",
    "1558-6": "fasting_glucose", "62292-8": "vitamin_d", "2160-0": "creatinine",
    "3016-3": "tsh", "11579-0": "tsh", "11580-8": "tsh",
}
_UNITS = {"%": "%", "mmol/mol": "mmol/mol", "mg/dl": "mg/dL", "mmol/l": "mmol/L", "ng/ml": "ng/mL", "nmol/l": "nmol/L", "umol/l": "umol/L",
          "µmol/l": "umol/L", "μmol/l": "umol/L", "miu/l": "mIU/L", "m[iu]/l": "mIU/L", "uiu/ml": "uIU/mL", "u[iu]/ml": "uIU/mL"}
_ORDERS = {"order", "original-order", "reflex-order", "filler-order", "instance-order"}
_ENDED = {"stopped", "completed", "cancelled"}
_FINAL = {"final", "amended", "corrected"}
_COMING = {"booked", "pending", "arrived", "checked-in"}


def belongs_to(resource: Row, patient_ref: str, base_url: str) -> bool:
    """A server that returns another person's record must not have it shown."""
    if resource.get("resourceType") == "Appointment":
        people = [(p.get("actor") or {}).get("reference") for p in resource.get("participant") or [] if isinstance(p, dict)]
    else:
        people = [((resource.get("subject") or resource.get("patient")) or {}).get("reference")]
    return any(p in {f"Patient/{patient_ref}", f"{base_url}/Patient/{patient_ref}"} for p in people)


def _name(value: Any) -> str:
    return " ".join(str(value or "").split())[:80]


def _local(value: Any) -> str:
    """A time with an offset, as the clock in India shows it. A server often sends UTC."""
    text = str(value or "")
    if "T" not in text:
        return text
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return text
    return (moment.astimezone(INDIA) if moment.tzinfo else moment).isoformat()


def _day(value: Any) -> str | None:
    day = _local(value)[:10]
    return day if len(day) == 10 else None


def _medicine_name(resource: Row, medicines: dict[str, Row]) -> str:
    if name := _text(resource.get("medicationCodeableConcept")):
        return _name(name)
    ref = resource.get("medicationReference") or {}
    target = str(ref.get("reference") or "")
    inside = next((c for c in resource.get("contained") or [] if isinstance(c, dict) and target == f"#{c.get('id')}"), None)
    found = inside or medicines.get(target.rsplit("/", 1)[-1])
    return _name(_text((found or {}).get("code")) or ref.get("display")) or NO_NAME


def _instructions(resource: Row) -> str:
    doses = [d for d in resource.get("dosageInstruction") or [] if isinstance(d, dict)]
    texts = [_name(d.get("patientInstruction") or d.get("text")) for d in doses]
    return "; ".join(t for t in texts if t)[:200] or ("See the record for the instructions" if doses else "Instructions " + NOT_RECORDED)


def medicine_rows(resources: list[Row]) -> tuple[list[Row], list[str]]:
    """Rows of MedicationRequest, and the medicines whose state a person must check (on hold, or state unknown)."""
    medicines = {str(r.get("id")): r for r in resources if r.get("resourceType") == "Medication"}
    rows: list[Row] = []
    check: list[str] = []
    for r in resources:
        if r.get("resourceType") != "MedicationRequest" or r.get("doNotPerform") is True or r.get("intent") not in _ORDERS:
            continue
        status, name = r.get("status"), _medicine_name(r, medicines)
        if status in {"entered-in-error", "draft"}:
            continue
        # A modifier extension can change the meaning of the whole record, and Sahay cannot read it.
        if r.get("modifierExtension") or (status != "active" and status not in _ENDED):
            check.append(f"{name} ({'on hold' if status == 'on-hold' else 'status not known'})")
            continue
        row = {"name": name, "instructions": _instructions(r), "prescriber": _name((r.get("requester") or {}).get("display")) or NOT_RECORDED,
               "specialty": "", "started_on": _day(r.get("authoredOn")) or NOT_RECORDED, "status": "active" if status == "active" else "stopped"}
        # A renewal repeats the same order. Keep the first date and one line.
        same = [x for x in rows if (x["name"].casefold(), x["instructions"], x["status"]) == (name.casefold(), row["instructions"], row["status"])]
        if same:
            rows = [{**x, "started_on": min(x["started_on"], row["started_on"])} if x is same[0] else x for x in rows]
        else:
            rows.append(row)
    current = {r["name"].casefold() for r in rows if r["status"] == "active"}
    rows = [r for r in rows if r["status"] == "active" or r["name"].casefold() not in current]
    return sorted(rows, key=lambda r: r["started_on"]), list(dict.fromkeys(check))


def _unit(quantity: Any) -> str:
    q = quantity if isinstance(quantity, dict) else {}
    for value in (q.get("code"), q.get("unit")):
        if known := _UNITS.get(str(value or "").strip().lower()):
            return known
    return ""


def _limit(analyte: str, unit: str, limits: Row, side: str) -> float | None:
    limit = limits.get(side) or {}
    value = limit.get("value")
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return labs.to_canonical(analyte, float(value), _unit(limit) or unit)[0]


def _when(r: Row) -> str | None:
    return _day(r.get("effectiveDateTime") or (r.get("effectivePeriod") or {}).get("start"))


def _lab(r: Row) -> Row | None:
    """A row for the trend, or None when anything about it is not certain."""
    codes = {ANALYTE_CODES[c["code"]] for c in (r.get("code") or {}).get("coding") or []
             if isinstance(c, dict) and c.get("system") == LOINC and c.get("code") in ANALYTE_CODES}
    q, day = r.get("valueQuantity"), _when(r)
    if len(codes) != 1 or r.get("modifierExtension") or r.get("status") not in _FINAL or day is None or not isinstance(q, dict) or q.get("comparator"):
        return None
    analyte, unit, value = codes.pop(), _unit(q), q.get("value")
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    ranges = r.get("referenceRange") or []
    limits = _first(ranges) if len(ranges) == 1 else {}  # several ranges depend on age or sex; the doctor chooses
    try:
        labs.to_canonical(analyte, float(value), unit)
        low, high = _limit(analyte, unit, limits, "low"), _limit(analyte, unit, limits, "high")
    except ValueError:
        return None
    return {"analyte": analyte, "value": float(value), "unit": unit, "collected_on": day, "ref_low": low, "ref_high": high,
            "lab": _name((_first(r.get("performer"))).get("display")) or "lab " + NOT_RECORDED}


def _as_written(r: Row) -> Row:
    q = r.get("valueQuantity")
    if isinstance(q, dict) and q.get("value") is not None:
        shown = f"{q.get('comparator') or ''}{q['value']} {q.get('unit') or q.get('code') or ''}"
    else:
        shown = r.get("valueString") or _text(r.get("valueCodeableConcept")) or "see the record"
    state = "" if r.get("status") in _FINAL else " (not final)"
    return {"test": _name(_text(r.get("code"))) or "Test without a name", "value": _name(shown) + state, "date": _when(r) or NOT_RECORDED}


def lab_rows(resources: list[Row]) -> tuple[list[Row], list[Row]]:
    """Results that can be compared over time, and every other result as the record shows it."""
    rows: list[Row] = []
    other: list[Row] = []
    for r in resources:
        if r.get("resourceType") != "Observation" or r.get("status") in {"entered-in-error", "cancelled"}:
            continue
        if row := _lab(r):
            rows.append(row)
        else:
            other.append(_as_written(r))
    return sorted(rows, key=lambda r: r["collected_on"]), sorted(other, key=lambda r: r["date"], reverse=True)


def _with(r: Row, kind: str) -> str:
    return next((_name((p.get("actor") or {}).get("display")) for p in r.get("participant") or [] if isinstance(p, dict)
                 and str((p.get("actor") or {}).get("reference") or "").rsplit("/", 2)[-2:-1] == [kind]), "")


def appointment_rows(resources: list[Row]) -> list[Row]:
    rows = [{"booking_id": _name(r.get("id")), "doctor": _with(r, "Practitioner") or "Doctor " + NOT_RECORDED,
             "specialty": _name(_text(_first(r.get("specialty"))) or _text(_first(r.get("serviceType")))) or "specialty " + NOT_RECORDED,
             "time": _local(r["start"])[:16].replace("T", " "), "mode": _with(r, "Location")}
            for r in resources if r.get("resourceType") == "Appointment" and r.get("status") in _COMING and r.get("start")]
    return sorted(rows, key=lambda r: r["time"])


def _hospital_number(resource: Row) -> str:
    """The number that the record itself calls a medical record number (type MR). Any other number can be a national one."""
    marked = {_name(i.get("value")) for i in resource.get("identifier") or [] if isinstance(i, dict) and i.get("value")
              and any(isinstance(c, dict) and c.get("code") == "MR" for c in (i.get("type") or {}).get("coding") or [])}
    return marked.pop() if len(marked) == 1 else ""


def person(resource: Row) -> Row:
    """What a staff member compares before they confirm a match."""
    names = [n for n in resource.get("name") or [] if isinstance(n, dict)]
    best = next((n for n in names if n.get("use") == "official"), names[0] if names else {})
    full = best.get("text") or " ".join([*(best.get("given") or []), best.get("family") or ""])
    return {"record_ref": str(resource.get("id") or ""), "name": _name(full) or "Name " + NOT_RECORDED,
            "birth_date": str(resource.get("birthDate") or NOT_RECORDED)[:12], "sex": _name(resource.get("gender")) or NOT_RECORDED,
            "hospital_number": _hospital_number(resource),
            "numbers": [_name(i.get("value")) for i in resource.get("identifier") or [] if isinstance(i, dict) and i.get("value")][:20]}
