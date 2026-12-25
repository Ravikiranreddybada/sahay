"""Graph state. Conversation-level fields persist across turns via the checkpointer;
turn-level fields are reset by guard_in so a stale tool result from turn 3 can never leak
into the answer of turn 4 (a real class of "context loss / context bleed" bugs)."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

MAX_MESSAGES = 20


def keep_recent(old: list[dict[str, str]] | None, new: list[dict[str, str]] | None) -> list[dict[str, str]]:
    """Append reducer with a cap. `operator.add` grew the checkpoint by two messages every
    turn forever: a 300-turn thread re-serialised ~300 messages on each step. Older turns
    live on in the rolling summary, which is what the prompt uses anyway."""
    return ((old or []) + (new or []))[-MAX_MESSAGES:]


class AgentState(TypedDict, total=False):
    # conversation-level (persisted)
    user_id: str
    thread_id: str
    messages: Annotated[list[dict[str, str]], keep_recent]
    entities: dict[str, str]
    previous_intent: str | None
    summary: str | None
    profile: dict[str, Any]
    offer: dict[str, Any] | None  # what was shown to choose from: open times or appointments (agent/appointments.py)

    # turn-level (reset each turn)
    query: str
    org: dict[str, Any] | None  # the organisation of the signed session; None is the default one
    deadline: float
    saved_notes: list[str]  # what the person asked to be remembered; preferences, never grounding
    pii_found: dict[str, int]
    injection_score: float
    read_only: bool
    triage: dict[str, Any]
    urgency_unchecked: bool  # the model check for an emergency failed: the reply must show the helplines
    intent: str
    confidence: float
    predicted: dict[str, Any] | None  # the classifier ran beside the emergency check
    first_part: dict[str, Any] | None  # a message with two questions: the answer from the records
    open_part: str | None  # and the question that is left for the documents
    search_query: str
    tool_results: list[dict[str, Any]]
    tool_steps: int
    pending_action: dict[str, Any] | None
    evidence: list[dict[str, Any]]
    corrected: bool  # the one wider search of this turn is used
    context_refs: list[str]
    context_text: str
    grounding_text: str  # tool results + KB evidence only: what the verifier checks facts against
    degraded: bool
    draft: dict[str, Any]
    verify: dict[str, Any]
    verify_attempts: int
    cache_hit: bool
    route: str
    final: dict[str, Any]


TURN_RESET: dict[str, Any] = {
    "saved_notes": [], "tool_results": [], "tool_steps": 0, "pending_action": None, "evidence": [], "corrected": False, "context_refs": [],
    "context_text": "", "grounding_text": "", "degraded": False, "draft": {}, "verify": {}, "verify_attempts": 0, "cache_hit": False,
    "final": {}, "route": "", "triage": {}, "predicted": None, "first_part": None, "open_part": None, "urgency_unchecked": False, "pii_found": {}, "injection_score": 0.0, "read_only": False,
}
