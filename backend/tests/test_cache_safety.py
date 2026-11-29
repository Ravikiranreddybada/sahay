from typing import Any

import numpy as np
import pytest

from sahay.reliability.cache import CACHEABLE_INTENTS, SemanticCache


class Embedder:
    def embed(self, _texts: list[str]) -> np.ndarray:
        return np.array([[1.0, 0.0]], dtype=np.float32)


@pytest.mark.asyncio
async def test_d2_put_rejects_value_with_user_data() -> None:
    cache = SemanticCache(Embedder())  # type: ignore[arg-type]
    await cache.put("refund", "policy_faq", "p1", "k1", {"draft": {"user_id": "U1"}}, shared=False)
    assert cache.entries == []


@pytest.mark.asyncio
async def test_d2_tool_skipped_turn_not_cached() -> None:
    cache = SemanticCache(Embedder())  # type: ignore[arg-type]
    await cache.put("claim", "policy_faq", "p1", "k1", {"draft": {}}, shared=False)
    assert await cache.get("claim", "policy_faq", "p1", "k1") is None


def test_d2_cacheable_intents_exclude_tool_driven() -> None:
    assert CACHEABLE_INTENTS == {"policy_faq", "refund_cancel"}


@pytest.mark.asyncio
async def test_d2_two_users_never_share_answer() -> None:
    cache = SemanticCache(Embedder())  # type: ignore[arg-type]
    personal: dict[str, Any] = {"draft": {"answer": "Claim CLM-1 is approved"}}
    await cache.put("claim status", "policy_faq", "p1", "k1", personal, shared=False)
    assert await cache.get("claim status", "policy_faq", "p1", "k1") is None
