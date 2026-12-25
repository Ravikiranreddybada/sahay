"""Dashboard numbers for one organisation.

``live`` is computed from the turns this visitor really had. ``sample`` is generated from a fixed
seed, so the dashboard can be read before anybody has chatted; every payload says which one it is.
"""

from __future__ import annotations

import json
import random
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..store.sql import SqlBackend
from .catalog import ORGS
from .clock import Period

MAX_TURNS = 500
ESCALATED = {"human_agent", "emergency"}
INTENT_LABELS = {
    "order_status": "Medicine orders", "refund_cancel": "Refunds and cancellations", "lab_booking": "Lab tests and reports",
    "consult_booking": "Doctors and appointments", "claim_status": "Claims", "vaccination_journey": "Vaccination",
    "surgery_journey": "Surgery", "health_records": "Medicines and records", "policy_faq": "Policy and health questions",
    "medical_advice": "Medical advice requests", "human_agent": "Asked for a person", "emergency": "Emergency",
    "chitchat": "Greetings",
}


async def _bodies(deps: Any, sql: SqlBackend, accounts: list[str]) -> list[dict[str, Any]]:
    if hasattr(deps.traces, "flush"):
        await deps.traces.flush()  # include the turn that just finished
    marks = ",".join("?" for _ in accounts)
    rows = await sql.fetch("traces", f"SELECT body FROM traces WHERE user_id IN ({marks}) ORDER BY started_at DESC LIMIT ?",
                           (*accounts, MAX_TURNS))
    return [json.loads(r["body"]) if isinstance(r["body"], str) else r["body"] for r in rows]


def turn(body: dict[str, Any]) -> dict[str, Any]:
    meta, intent = body.get("meta", {}), body.get("meta", {}).get("intent") or "unknown"
    return {
        "day": datetime.fromtimestamp(body["started_at"], UTC).date().isoformat(), "thread": body["thread_id"], "intent": intent,
        "latency_ms": body["totals"]["latency_ms"], "cost_usd": body["totals"]["cost_usd"], "grounded": bool(meta.get("grounded")),
        "escalated": intent in ESCALATED, "abstained": bool(meta.get("abstained")),
        "tools": [s["name"].removeprefix("tool.") for s in body.get("spans", []) if s["kind"] == "tool" and s["name"] != "tool.get_member_profile"],
    }


def _percentile(values: list[float], share: float) -> int | None:
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(share * len(ordered)))]) if ordered else None


def _summary(turns: list[dict[str, Any]], days: int, today: date) -> dict[str, Any]:
    first = today - timedelta(days=days - 1)
    turns = [t for t in turns if t["day"] >= first.isoformat()]
    n = len(turns)
    answers = [t for t in turns if not t["escalated"] and not t["abstained"]]
    answered, checked = len(answers), sum(t["grounded"] for t in answers)
    per_day, intents = Counter(t["day"] for t in turns), Counter(t["intent"] for t in turns)
    latency = [t["latency_ms"] for t in turns]
    share = lambda k: round(100 * k / n) if n else None  # noqa: E731
    return {
        "turns": n, "conversations": len({t["thread"] for t in turns}), "answered_pct": share(answered),
        # A refusal passes the check too, so the check is counted among real answers only. Success is out of every turn.
        "success_pct": share(checked), "grounded_pct": round(100 * checked / answered) if answered else None,
        "escalated": sum(t["escalated"] for t in turns),
        "abstained": sum(t["abstained"] and not t["escalated"] for t in turns),
        "emergencies": intents.get("emergency", 0), "p50_ms": _percentile(latency, 0.5), "p95_ms": _percentile(latency, 0.95),
        "cost_usd": round(sum(t["cost_usd"] for t in turns), 5),
        "by_day": [{"day": (d := (first + timedelta(days=i)).isoformat()), "turns": per_day.get(d, 0)} for i in range(days)],
        "by_intent": [{"intent": k, "label": INTENT_LABELS.get(k, k.replace("_", " ")), "turns": v} for k, v in intents.most_common(8)],
        "by_tool": [{"tool": k, "calls": v} for k, v in Counter(x for t in turns for x in t["tools"]).most_common(8)],
        "outcomes": [{"label": "Answered", "turns": answered},
                     {"label": "Did not know", "turns": sum(t["abstained"] and not t["escalated"] for t in turns)},
                     {"label": "Sent to a person", "turns": sum(t["escalated"] for t in turns)}],
    }


async def live(deps: Any, accounts: list[str], days: int) -> dict[str, Any]:
    # A turn that stops for a yes or no has no intent yet; the turn that follows the answer is counted instead.
    turns = [turn(b) for b in await _bodies(deps, deps.sql, accounts) if b.get("meta", {}).get("intent")]
    return {"source": "live", "synthetic": False, "days": days, **_summary(turns, days, datetime.now(UTC).date())}


_MIX: dict[str, list[tuple[str, int, tuple[str, ...]]]] = {
    "hospital": [("consult_booking", 38, ("search_doctor_slots",)), ("policy_faq", 22, ()), ("lab_booking", 12, ("get_lab_report_status",)),
                 ("health_records", 11, ("get_medication_list",)), ("claim_status", 9, ("get_claim_status",)), ("human_agent", 5, ()),
                 ("medical_advice", 2, ()), ("emergency", 1, ())],
    "clinic": [("consult_booking", 46, ("search_doctor_slots",)), ("vaccination_journey", 20, ("get_vaccination_schedule",)),
               ("policy_faq", 18, ()), ("health_records", 10, ("get_medication_list",)), ("human_agent", 5, ()), ("emergency", 1, ())],
    "diagnostics": [("lab_booking", 58, ("get_lab_report_status",)), ("policy_faq", 28, ()), ("health_records", 8, ("get_lab_trends",)),
                    ("human_agent", 6, ())],
    "insurance": [("claim_status", 60, ("get_claim_status",)), ("policy_faq", 30, ()), ("human_agent", 10, ())],
}


def _made_up(org_id: str, days: list[date]) -> list[dict[str, Any]]:
    """Synthetic traffic, the same for everybody on the same day. It measures nothing."""
    rng, mix = random.Random(f"sahay-sample-{org_id}"), _MIX[ORGS[org_id].kind]
    turns: list[dict[str, Any]] = []
    for back, day in enumerate(days):
        for i in range(rng.randint(24, 44) if day.weekday() < 5 else rng.randint(10, 20)):
            intent, _, tools = rng.choices(mix, weights=[m[1] for m in mix])[0]
            abstained = intent == "policy_faq" and rng.random() < 0.12
            turns.append({"day": day.isoformat(), "thread": f"{back}-{i // 3}", "intent": intent, "cost_usd": 0.0,
                          "latency_ms": rng.lognormvariate(7.2, 0.45), "grounded": not abstained,
                          "escalated": intent in ESCALATED, "abstained": abstained, "tools": list(tools)})
    return turns


def sample(org_id: str, days: int, today: date | None = None) -> dict[str, Any]:
    end = today or datetime.now(UTC).date()
    turns = _made_up(org_id, [end - timedelta(days=back) for back in range(30)])
    return {"source": "sample", "synthetic": True, "days": days, **_summary(turns, days, end)}


def sample_turns(org_id: str, period: Period) -> list[dict[str, Any]]:
    return _made_up(org_id, [period.first + timedelta(days=i) for i in range((period.last - period.first).days + 1)])
