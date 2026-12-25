"""Optional model triage that may raise urgency but never lower rule-based triage."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from ..llm.structured import structured
from ..obs import metrics

log = logging.getLogger("sahay.safety")
CHECK_TIMEOUT_S = 4.0
SYSTEM = (
    "Decide whether this message describes a medical emergency happening now: a credible, immediate "
    "danger to someone's life or safety, including thoughts of self-harm. The message may be in any "
    "language. Past illness, insurance or report requests, and general health questions are not "
    "emergencies. A question whether a hospital offers a treatment or unit, its price or its opening hours is not "
    "an emergency either, unless the message says that somebody needs it now. Do not give advice."
)


class UrgencyAssessment(BaseModel):
    emergency: bool = False
    category: Literal["self_harm", "other"] = "other"


@dataclass(frozen=True)
class UrgencyCheck:
    """``category`` is set for an emergency. ``unavailable`` means that no model looked, so the reply must carry the helplines."""

    category: str | None = None
    unavailable: bool = False


async def model_raises_urgency(router, text: str, *, timeout_s: float = CHECK_TIMEOUT_S) -> UrgencyCheck:
    """Ask the model for an emergency that the fixed rules did not find.

    Offline mode has no model to ask. A timeout, a provider error or the router's offline fallback is not the
    answer "no emergency": it is reported as ``unavailable``, logged and counted.
    """
    if router.mode == "offline":
        return UrgencyCheck()
    try:
        async with asyncio.timeout(timeout_s):
            result = await structured(
                router, UrgencyAssessment, tier="fast", system=SYSTEM,
                messages=[{"role": "user", "content": text}], task="emergency_triage", max_tokens=80,
            )
    except Exception as exc:  # noqa: BLE001 - whatever failed, the person still gets the helplines
        log.warning("emergency check unavailable: %s", type(exc).__name__)
        metrics.URGENCY_CHECKS.labels("unavailable").inc()
        return UrgencyCheck(unavailable=True)
    metrics.URGENCY_CHECKS.labels("emergency" if result.emergency else "clear").inc()
    if not result.emergency:
        return UrgencyCheck()
    return UrgencyCheck("self_harm" if result.category == "self_harm" else "model_review")
