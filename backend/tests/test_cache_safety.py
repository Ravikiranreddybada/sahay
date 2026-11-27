"""D-2: the shared semantic cache must never hold a per-user answer. Safety must be enforced
at the cache layer itself (not only by the one check in the graph), and CACHEABLE_INTENTS
must exclude tool-driven (per-user) intents."""

import pytest

from sahay.rag.embed import HashingEmbedder
from sahay.reliability.cache import CACHEABLE_INTENTS, SemanticCache


def make_cache(**kw):
    return SemanticCache(HashingEmbedder(), threshold=0.1, **kw)


def test_d2_cacheable_intents_exclude_tool_driven():
    # these are tool-driven / per-user by nature: a shared cache must never serve them
    for intent in ("lab_booking", "claim_status", "vaccination_journey", "surgery_journey",
                   "consult_booking", "order_status"):
        assert intent not in CACHEABLE_INTENTS, f"{intent} is tool-driven and must not be cacheable"
    assert CACHEABLE_INTENTS == {"policy_faq", "refund_cancel"}


async def test_d2_put_rejects_value_with_user_data():
    cache = make_cache()
    await cache.put("when is my lab report ready", "policy_faq", "v1", "kb1",
                     {"draft": {"answer": "your report for booking B-123 is ready"}, "evidence": []},
                     tool_results=[{"tool": "get_lab_booking", "result": {"booking_id": "B-123"}}])
    got = await cache.get("when is my lab report ready", "policy_faq", "v1", "kb1")
    assert got is None, "a value from a turn with tool results must be rejected at put(), not just upstream"


async def test_d2_tool_skipped_turn_not_cached():
    cache = make_cache()
    # the tool's result is None (skipped/declined), but a tool step was still attempted:
    # that alone must be enough to reject the put, not just a populated result.
    await cache.put("what is the refund window", "refund_cancel", "v1", "kb1",
                     {"draft": {"answer": "x"}, "evidence": []},
                     tool_results=[{"tool": "cancel_order", "result": None}])
    got = await cache.get("what is the refund window", "refund_cancel", "v1", "kb1")
    assert got is None


async def test_d2_two_users_never_share_answer():
    cache = make_cache()
    # user A's turn used a tool (per-user data) and must never reach the shared cache
    await cache.put("refund time for a lab test", "refund_cancel", "v1", "kb1",
                     {"draft": {"answer": "your refund R-999 was processed"}, "evidence": []},
                     tool_results=[{"tool": "get_refund_status", "result": {"refund_id": "R-999"}}])
    # user B asks the same question; must get a clean miss, never user A's leaked draft
    got = await cache.get("refund time for a lab test", "refund_cancel", "v1", "kb1")
    assert got is None


async def test_d2_safe_put_without_tool_results_still_works():
    cache = make_cache()
    await cache.put("refund time for a lab test", "refund_cancel", "v1", "kb1", {"draft": {"answer": "ok"}, "evidence": []})
    got = await cache.get("refund time for a lab test", "refund_cancel", "v1", "kb1")
    assert got is not None and got["draft"]["answer"] == "ok"
