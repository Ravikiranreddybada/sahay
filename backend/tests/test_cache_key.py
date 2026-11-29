import numpy as np
import pytest

from sahay.reliability.cache import SemanticCache


class Embedder:
    def embed(self, _texts: list[str]) -> np.ndarray:
        return np.array([[1.0, 0.0]], dtype=np.float32)


@pytest.mark.asyncio
async def test_d3_hinglish_does_not_hit_english_entry() -> None:
    cache = SemanticCache(Embedder())  # type: ignore[arg-type]
    await cache.put("refund", "policy_faq", "p", "k", {"answer": "English"}, shared=True, language="en")
    assert await cache.get("refund", "policy_faq", "p", "k", language="hi-Latn") is None


@pytest.mark.asyncio
async def test_d3_whatsapp_entry_not_served_to_web() -> None:
    cache = SemanticCache(Embedder())  # type: ignore[arg-type]
    await cache.put("refund", "policy_faq", "p", "k", {"answer": "WA"}, shared=True, channel="whatsapp")
    assert await cache.get("refund", "policy_faq", "p", "k", channel="web") is None


@pytest.mark.asyncio
async def test_d3_same_language_same_channel_hits() -> None:
    cache = SemanticCache(Embedder())  # type: ignore[arg-type]
    await cache.put("refund", "policy_faq", "p", "k", {"answer": "same"}, shared=True, language="en", channel="web")
    hit = await cache.get("refund", "policy_faq", "p", "k", language="en", channel="web")
    assert hit and hit["answer"] == "same"
