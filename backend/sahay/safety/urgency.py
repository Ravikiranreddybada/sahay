"""Optional model triage that may raise urgency but never lower rule-based triage."""

from __future__ import annotations

import asyncio
from typing import Literal

from pydantic import BaseModel

from ..llm.structured import structured

SYSTEM = (
    "Decide whether this message describes a medical emergency happening now: a credible, immediate "
    "danger to someone's life or safety, including thoughts of self-harm. The message may be in any "
    "language. Past illness, insurance or report requests, and general health questions are not "
    "emergencies. Do not give advice."
)


class UrgencyAssessment(BaseModel):
    emergency: bool = False
    category: Literal["self_harm", "other"] = "other"


async def model_raises_urgency(router, text: str, *, timeout_s: float = 4.0) -> str | None:
    """Return a category only when a real model identifies an emergency.

    Offline mode has no model to ask. Network, model, schema and timeout failures mean
    "no additional signal": the deterministic rules have already run.
    """
    if router.mode == "offline":
        return None
    try:
        async with asyncio.timeout(timeout_s):
            result = await structured(
                router, UrgencyAssessment, tier="fast", system=SYSTEM,
                messages=[{"role": "user", "content": text}], task="emergency_triage", max_tokens=80,
            )
    except Exception:
        return None
    if not result.emergency:
        return None
    return "self_harm" if result.category == "self_harm" else "model_review"
