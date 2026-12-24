"""Build one report. No model writes any part of it: every line is a fixed word or a recorded fact."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from .facts import Call, Facts, NoFact
from .sections import SECTIONS, View
from .template import Template
from .words import WORDS

log = logging.getLogger("sahay.reports")


async def _section(section_id: str, facts: Facts, view: View) -> dict[str, Any]:
    base = {"id": section_id, "title": view[section_id], "items": [], "notes": [], "sources": []}
    try:
        part = await SECTIONS[section_id].build(facts, view)
    except NoFact as exc:
        state = "empty" if exc.reason == "none" else exc.reason
        return {**base, "state": state, "message": view[f"none_{section_id}" if state == "empty" else state]}
    except Exception as exc:  # noqa: BLE001 - one unreadable record must not lose the whole report
        log.error("report section %s failed: %s", section_id, type(exc).__name__)
        return {**base, "state": "unavailable", "message": view["unavailable"]}
    return {**base, "state": "ready" if part.items else "empty", "message": "" if part.items else view[f"none_{section_id}"],
            "items": part.items, "notes": part.notes, "sources": [f"tool:{t}" for t in part.tools]}


async def build_report(call: Call, *, org: dict[str, Any], title: str, template: Template, patient: str) -> dict[str, Any]:
    """`call` runs one record tool as an account that may read it. Patient, date, sources and safety are always there."""
    facts = Facts(call, frozenset(org["tools"]))
    view = View(template.language, template.reader, frozenset(template.sections))
    sections = await asyncio.gather(*(_section(s, facts, view) for s in template.sections))
    return {
        "title": view[title], "organisation": {"id": org["id"], "name": org["name"], "city": org["city"]},
        "patient": patient, "language": template.language, "reader": template.reader,
        "made_at": datetime.now(UTC).isoformat(timespec="seconds"), "sections": list(sections),
        "complete": all(s["state"] in {"ready", "empty"} and view["partial"] not in s["notes"] for s in sections),
        "sources": sorted({src for s in sections for src in s["sources"]}),
        "safety": WORDS[template.language]["safety"],
    }
