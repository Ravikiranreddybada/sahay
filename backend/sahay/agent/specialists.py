"""Supervisor and specialists. The classifier is the supervisor: its intent picks one specialist,
which gets that intent's tools (hub.INTENT_TOOLS) and its own instructions for planning and
answering. Emergency, confirmation, retrieval and verification stay shared, so no specialist can
skip them. Behind `specialists` (off by default) until a real-model eval shows it is no worse.
"""

from __future__ import annotations

SPECIALISTS: dict[str, tuple[str, ...]] = {
    "orders": ("order_status", "refund_cancel"),
    "claims": ("claim_status",),
    "care": ("lab_booking", "consult_booking", "vaccination_journey", "surgery_journey"),
    "health_records": ("health_records",),
}
_BY_INTENT = {intent: name for name, intents in SPECIALISTS.items() for intent in intents}


def specialist_for(intent: str) -> str | None:
    """None for intents with no records of their own (policy questions, small talk): the general prompt serves them."""
    return _BY_INTENT.get(intent)
