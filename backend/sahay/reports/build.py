"""Build one report. No model writes any part of it: every line is a fixed word or a recorded fact."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from ..tenancy.live import LIVE_TOOLS, is_live
from .facts import Call, Facts, NoFact
from .sections import SECTIONS, View
from .template import Template
from .words import WORDS

log = logging.getLogger("sahay.reports")


async def _section(section_id: str, facts: Facts, view: View, live: bool) -> dict[str, Any]:
    base = {"id": section_id, "title": view[section_id], "items": [], "notes": [], "sources": [], "read_from": [], "columns": []}
    try:
        part = await SECTIONS[section_id].build(facts, view)
    except NoFact as exc:
        state = "empty" if exc.reason == "none" else exc.reason
        # "Off" can be switched on again; a section that no live client can fill needs other words.
        no_source = state == "off" and live and not set(SECTIONS[section_id].tools) & LIVE_TOOLS
        return {**base, "state": state, "message": view[f"none_{section_id}" if state == "empty" else "no_source" if no_source else state]}
    except Exception as exc:  # noqa: BLE001 - one unreadable record must not lose the whole report
        log.error("report section %s failed: %s", section_id, type(exc).__name__)
        return {**base, "state": "unavailable", "message": view["unavailable"]}
    reads = [facts.read[t] for t in part.tools if t in facts.read]
    notes = part.notes if all(r["complete"] for r in reads) or view["partial"] in part.notes else [*part.notes, view["partial"]]
    # "Nothing on record" is said only when the whole record was read.
    message = "" if part.items else view["partial" if view["partial"] in notes else f"none_{section_id}"]
    return {**base, "state": "ready" if part.items else "empty", "message": message, "items": part.items,
            "columns": [{"id": c.removeprefix("col_"), "label": view[c]} for c in part.columns],
            "notes": notes if part.items else [n for n in notes if n != message], "sources": [f"tool:{t}" for t in part.tools],
            "read_from": [f"{r['system']}, {view.day(r['read_at'])}" for r in reads[:1]]}


async def build_report(call: Call, *, org: dict[str, Any], title: str, template: Template, patient: str,
                       identity: dict[str, Any] | None = None, number: str = "") -> dict[str, Any]:
    """`call` runs one record tool as an account that may read it. Patient, date, sources and safety are always there."""
    facts = Facts(call, frozenset(org["tools"]))
    view = View(template.language, template.reader, frozenset(template.sections))
    sections = await asyncio.gather(*(_section(s, facts, view, is_live(org["id"])) for s in template.sections))
    return {
        "title": view[title], "organisation": {"id": org["id"], "name": org["name"], "city": org["city"]},
        "patient": patient, "identity": identity, "number": number, "basis": view[f"basis_{title}"], "language": template.language, "reader": template.reader,
        "made_at": datetime.now(UTC).isoformat(timespec="seconds"), "sections": list(sections),
        "complete": (identity is None or identity["read"]) and all(s["state"] in {"ready", "empty"} and view["partial"] not in [*s["notes"], s["message"]] for s in sections),
        "sources": sorted({src for s in sections for src in s["sources"]}),
        "safety": WORDS[template.language]["safety"],
    }
