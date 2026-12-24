"""The blocks a report can be made of. An organisation chooses blocks; it cannot write its own.

A block returns facts in one shape, so the page and the printed copy need one renderer. It states what a
record says and never interprets it.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .facts import Facts, NoFact
from .words import WORDS, Language, Reader, day

MAX_CLAIMS = 5
MAX_QUESTIONS = 6
ATTENTION = {"high", "low", "overdue", "major", "rising"}


@dataclass(frozen=True)
class Part:
    items: list[dict[str, Any]]
    tools: tuple[str, ...]
    notes: list[str] = field(default_factory=list)
    columns: tuple[str, ...] = ()  # the headings of the table; each item has one cell for each of them


@dataclass(frozen=True)
class View:
    """The choices that change how a fact is shown."""

    language: Language
    reader: Reader
    chosen: frozenset[str]

    def __getitem__(self, key: str) -> str:
        return WORDS[self.language].get(key, key.replace("_", " "))

    def day(self, value: object) -> str:
        return day(value, self.language)

    @property
    def doctor(self) -> bool:
        return self.reader == "doctor"


Build = Callable[[Facts, View], Awaitable[Part]]


@dataclass(frozen=True)
class Section:
    id: str
    summary: str
    tools: tuple[str, ...]  # any one of these is enough
    build: Build


def item(label: str, value: str = "", details: list[str] | None = None, flag: str = "", flag_text: str = "",
         points: list[dict[str, Any]] | None = None, cells: tuple[str, ...] = (), more: list[str] | None = None) -> dict[str, Any]:
    """`cells` are the same facts in table form, and `more` is what the table has no column for."""
    return {"label": label, "value": value, "details": details or [], "flag": flag, "flag_text": flag_text,
            "attention": flag in ATTENTION, "points": points or [], "cells": list(cells), "more": more or []}


def rupees(amount: float) -> str:
    return f"₹{amount:,.0f}" if amount == int(amount) else f"₹{amount:,.2f}"


async def _appointment(facts: Facts, view: View) -> Part:
    """The soonest visit from today, from the bookings made here and from the record."""
    found: list[dict[str, Any]] = []
    used: list[str] = []
    failed: NoFact | None = None
    for tool in ("list_appointments", "get_visit_brief"):
        if not facts.on(tool):
            continue
        try:
            data = await facts.get(tool)
        except NoFact as exc:
            failed = exc if exc.reason == "unavailable" else failed
            continue
        used.append(tool)
        found += data["appointments"] if tool == "list_appointments" else [data["appointment"]] if data["appointment"] else []
    if not used:
        raise failed or NoFact("none")
    ahead = sorted((a for a in found if str(a["time"]) >= date.today().isoformat()), key=lambda a: str(a["time"]))
    notes = [view["partial"]] if failed else []
    return Part([item(a["doctor"], view.day(a["time"]), [x for x in (a["specialty"].capitalize(), view[a["mode"]]) if x],
                      cells=(view.day(a["time"]), a["doctor"], a["specialty"].capitalize(), view[a["mode"]]))
                 for a in ahead[:1]], tuple(used), notes, ("col_when", "col_doctor", "col_specialty", "col_mode"))


async def _medicines(facts: Facts, view: View) -> Part:
    data = await facts.get("get_medication_list")
    items = []
    for m in data["medications"]:
        cells: tuple[str, ...] = (m["name"], m["instructions"], m["prescriber"])
        details = [f"{view['prescriber']}: {m['prescriber']}"]
        if view.doctor:
            details = [f"{view['contains']}: {', '.join(m['molecules']) or '?'} ({m['strength'] or '?'})", *details,
                       f"{view['since']}: {view.day(m['started_on'])}"]
            cells = (*cells, ", ".join(m["molecules"]) or view["not_known"], view.day(m["started_on"]))
        items.append(item(m["name"], m["instructions"], details, cells=cells))
    blank = ("",) * (3 if view.doctor else 1)
    items += [item(name, view["check_status"], cells=(name, view["check_status"], *blank)) for name in data.get("check_status", [])]
    # A reader must not take a missing section for "no interactions".
    notes = [view["no_interactions_section"]] if items and "interactions" not in view.chosen else []
    columns = ("col_medicine", "col_how", "prescriber", *(("contains", "since") if view.doctor else ()))
    return Part(items, ("get_medication_list",), notes, columns)


async def _interactions(facts: Facts, view: View) -> Part:
    data = await facts.get("get_medication_list")
    items = [item(" + ".join(i["products"]), i["effect"], [f"{view['source']}: {i['source']}"] if view.doctor else [],
                  i["severity"], view[i["severity"]],
                  cells=(" + ".join(i["products"]), i["effect"], view[i["severity"]], *((i["source"],) if view.doctor else ())))
             for i in data["interactions"]]
    items += [item(" + ".join(d["products"]), d["molecule"], [f"{view['prescriber']}: {', '.join(d['prescribers'])}"],
                   "major", view["same_molecule"],
                   cells=(" + ".join(d["products"]), d["molecule"], view["same_molecule"], *((", ".join(d["prescribers"]),) if view.doctor else ())))
              for d in data["duplicates"]]
    return Part(items, ("get_medication_list",), [view["coverage"]] if data.get("coverage_note") else [],
                ("col_medicines", "col_recorded", "status", *(("source",) if view.doctor else ())))


RESULT_COLUMNS = ("col_test", "col_result", "col_unit", "col_range", "status", "col_date", "col_lab")


def plain_range(text: str | None, unit: str) -> str:
    """'below 100 mg/dL' becomes '≤ 100': the unit has its own column, and a sign needs no translation."""
    bare = (text or "").removesuffix(f" {unit}")
    return bare.replace("below ", "≤ ").replace("above ", "≥ ").replace("-", "–")


def _trend(t: dict[str, Any], view: View) -> dict[str, Any]:
    last = t["points"][-1]
    more: list[str] = []
    details = [f"{view['range']}: {t['reference_range']}"] if t.get("reference_range") else []
    if t.get("change"):
        first = t["points"][0]
        details.append(f"{view['change']}: {first['value']:g} → {last['value']:g} {t['unit']} "
                       f"({view.day(first['date'])} – {view.day(last['date'])})")
    if view.doctor:
        more = [f"{view['reported_as']}, {view.day(p['date'])}: {p['reported_as']} ({p['conversion']})" for p in t["points"] if p.get("reported_as")]
        details += [f"{view['reported_as']}: {p['reported_as']} ({p['conversion']})" for p in t["points"] if p.get("reported_as")]
        details.append(f"{view['source']}: {', '.join(t['labs'])}")
    flag = t["latest_flag"]
    if flag in {"in_range", "no_range"} and t.get("steady_rise"):
        flag = "rising"
    return item(t["analyte"], f"{last['value']:g} {t['unit']}", details, flag, view[flag],
                [{"date": view.day(p["date"]), "value": p["value"], "lab": p["lab"], "flag": p["flag"]} for p in t["points"]],
                (t["analyte"], f"{last['value']:g}", t["unit"], plain_range(t.get("reference_range"), t["unit"]) or view["not_recorded"],
                 view[flag], view.day(last["date"]), last["lab"]), more)


async def _labs(facts: Facts, view: View) -> Part:
    if facts.on("get_lab_trends"):
        trends, used = (await facts.get("get_lab_trends"))["trends"], "get_lab_trends"
    else:
        trends, used = (await facts.get("get_visit_brief"))["labs_to_discuss"], "get_visit_brief"
    shown = [t for t in trends if t["latest_flag"] in {"high", "low"} or t.get("steady_rise")]
    return Part([_trend(t, view) for t in shown], (used,), columns=RESULT_COLUMNS)


async def _results(facts: Facts, view: View) -> Part:
    data = await facts.get("get_lab_trends")
    # A result that cannot be compared over time is shown as the record has it.
    other = [item(o["test"], o["value"], [view.day(o["date"])], cells=(o["test"], o["value"], "", view["not_recorded"], "", view.day(o["date"]), ""))
             for o in data.get("other_results", [])]
    more = data.get("other_results_total", 0) > len(other)
    return Part([*(_trend(t, view) for t in data["trends"]), *other], ("get_lab_trends",), [view["more_results"]] if more else [],
                RESULT_COLUMNS)


async def _vaccines(facts: Facts, view: View) -> Part:
    data = await facts.get("get_vaccination_schedule")
    child, coming = data["child_name"], data["next_due"]

    def dose(name: str, due: object, state: str) -> dict[str, Any]:
        return item(f"{child}: {name}", view.day(due), flag=state, flag_text=view[state], cells=(child, name, view.day(due), view[state]))

    items = [dose(v["vaccine"], v["due_date"], "overdue") for v in data["overdue"]]
    if coming:
        items += [dose(name, coming["due_date"], "due") for name in (coming["vaccine"], *data["also_due_same_day"])]
    return Part(items, ("get_vaccination_schedule",), [f"{view['given']}: {', '.join(data['completed'])}"] if data["completed"] else [],
                ("col_child", "col_vaccine", "col_due", "status"))


async def _questions(facts: Facts, view: View) -> Part:
    data = await facts.get("get_visit_brief")
    asks = [view["q_duplicate"].format(molecule=d["molecule"], products=" + ".join(d["products"])) for d in data["duplicates"]]
    asks += [view["q_interaction"].format(products=" + ".join(i["products"]), severity=view[i["severity"]].lower())
             for i in data["interactions"]]
    for t in data["labs_to_discuss"]:
        key = t["latest_flag"] if t["latest_flag"] in {"high", "low"} else "rising"
        asks.append(view[f"q_{key}"].format(analyte=t["analyte"], value=f"{t['points'][-1]['value']:g} {t['unit']}"))
    return Part([item(q) for q in asks[:MAX_QUESTIONS]], ("get_visit_brief",))


async def _each_claim(facts: Facts, view: View) -> tuple[list[dict[str, Any]], list[str]]:
    claims, failed = [], 0
    listed = (await facts.get("list_claims"))["claims"]
    for row in listed[:MAX_CLAIMS]:
        try:
            claims.append(await facts.get("get_claim_status", claim_id=row["claim_id"]))
        except NoFact:
            failed += 1
    if listed and not claims:
        raise NoFact("unavailable")
    return claims, [view["partial"]] if failed or len(listed) > MAX_CLAIMS else []


def _status(claim: dict[str, Any], view: View) -> str:
    return view["approved_status" if claim["status"] == "approved" else claim["status"]]


async def _claims(facts: Facts, view: View) -> Part:
    claims, notes = await _each_claim(facts, view)
    items = []
    for c in claims:
        details = [c["hospital"], f"{view['claimed']}: {rupees(c['claimed_amount'])}"]
        if c["approved_amount"]:
            details.append(f"{view['approved']}: {rupees(c['approved_amount'])}")
        items.append(item(c["claim_id"], _status(c, view), [*details, f"{view['updated']}: {view.day(c['updated_at'])}"], cells=(
            c["claim_id"], c["hospital"], rupees(c["claimed_amount"]), rupees(c["approved_amount"]) if c["approved_amount"] else "",
            _status(c, view), view.day(c["updated_at"]))))
    return Part(items, ("list_claims", "get_claim_status"), notes,
                ("col_claim", "col_hospital", "claimed", "approved", "status", "updated"))


async def _documents(facts: Facts, view: View) -> Part:
    claims, notes = await _each_claim(facts, view)
    items = [item(name.strip(), c["claim_id"], cells=(c["claim_id"], name.strip()))
             for c in claims for name in (c["pending_documents"] or "").split(";") if name.strip()]
    return Part(items, ("get_claim_status",), notes, ("col_claim", "col_document"))


async def _next_steps(facts: Facts, view: View) -> Part:
    claims, notes = await _each_claim(facts, view)
    steps = [(c["claim_id"], view[f"step_{c['status']}" if f"step_{c['status']}" in WORDS["en"] else "step_other"]) for c in claims]
    return Part([item(*step, cells=step) for step in steps], ("get_claim_status",), notes, ("col_claim", "next_steps"))


SECTIONS: dict[str, Section] = {s.id: s for s in (
    Section("appointment", "The next visit from today.", ("list_appointments", "get_visit_brief"), _appointment),
    Section("medicines", "Each current medicine and how to take it.", ("get_medication_list",), _medicines),
    Section("interactions", "Interactions and duplicates that a source records.", ("get_medication_list",), _interactions),
    Section("labs", "Only results that are out of range or rising.", ("get_lab_trends", "get_visit_brief"), _labs),
    Section("results", "Every result, with the range and the change.", ("get_lab_trends",), _results),
    Section("vaccines", "Overdue doses and the next dose.", ("get_vaccination_schedule",), _vaccines),
    Section("questions", "Questions made from the flags in the record.", ("get_visit_brief",), _questions),
    Section("claims", "Each claim with its status and amounts.", ("get_claim_status",), _claims),
    Section("documents", "What the insurer still needs.", ("get_claim_status",), _documents),
    Section("next_steps", "One plain next step for each claim.", ("get_claim_status",), _next_steps),
)}
