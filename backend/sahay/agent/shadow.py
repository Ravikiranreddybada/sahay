"""Shadow evaluation helpers: candidate results are stored separately from visible answers."""

from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable
from typing import Any

from ..safety.pii import redact


async def run_shadow(current_answer: str, query: str, candidate: Callable[[str], Awaitable[str]], store: Callable[[dict[str, Any]], Any]) -> str:
    """Persist a redacted candidate result while always returning the live answer unchanged."""
    record: dict[str, Any] = {"query": redact(query).text}
    try:
        record["output"] = redact(await candidate(query)).text
    except Exception as exc:
        record["error"] = type(exc).__name__
    stored = store(record)
    if hasattr(stored, "__await__"):
        await stored
    return current_answer


def should_sample(trace_id: str, rate: float) -> bool:
    if not 0 < rate <= 1:
        return False
    value = int.from_bytes(hashlib.sha256(trace_id.encode()).digest()[:4], "big") / 2**32
    return value < rate


def calibration_report(samples: list[dict[str, Any]], bins: int = 10) -> dict[str, Any]:
    rows = []
    for index in range(bins):
        low, high = index / bins, (index + 1) / bins
        selected = [row for row in samples if low <= float(row["confidence"]) < high or
                    index == bins - 1 and float(row["confidence"]) == 1]
        if selected:
            rows.append({"low": low, "high": high, "count": len(selected),
                         "accuracy": sum(bool(row["correct"]) for row in selected) / len(selected)})
    return {"abstention_rate": sum(bool(row.get("abstained")) for row in samples) / len(samples) if samples else 0.0,
            "samples": len(samples), "bins": rows}


def feedback_case_draft(text: str, intent: str, *, rating: int) -> dict[str, Any]:
    digest = hashlib.sha256(f"{intent}|{text}|{rating}".encode()).hexdigest()[:12]
    return {"id": f"feedback-draft-{digest}", "intent": intent, "turns": [redact(text).text],
            "expect": {}, "needs_review": True, "feedback_rating": rating}
