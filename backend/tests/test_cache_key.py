"""D-3: the cache key must include language, tenant, and channel. Without it, a Hindi/Hinglish
phrasing can be served an English cached answer, and a WhatsApp-only answer (no citations UI)
can leak to web or the reverse."""

import pytest

from sahay.rag.embed import HashingEmbedder
from sahay.reliability.cache import SemanticCache


def make_cache(**kw):
    return SemanticCache(HashingEmbedder(), threshold=0.1, **kw)


async def test_d3_hinglish_does_not_hit_english_entry():
    cache = make_cache()
    await cache.put("what is the refund window", "policy_faq", "v1", "kb1", {"draft": {"answer": "en"}, "evidence": []},
                     language="en")
    got = await cache.get("what is the refund window", "policy_faq", "v1", "kb1", language="hi-Latn")
    assert got is None, "a different language must not hit an entry cached under another language"


async def test_d3_whatsapp_entry_not_served_to_web():
    cache = make_cache()
    await cache.put("what is the refund window", "policy_faq", "v1", "kb1", {"draft": {"answer": "wa"}, "evidence": []},
                     channel="whatsapp")
    got_web = await cache.get("what is the refund window", "policy_faq", "v1", "kb1", channel="web")
    assert got_web is None, "a WhatsApp-channel entry must not be served to web, and the reverse"
    got_wa = await cache.get("what is the refund window", "policy_faq", "v1", "kb1", channel="whatsapp")
    assert got_wa is not None and got_wa["draft"]["answer"] == "wa"


async def test_d3_same_language_same_channel_hits():
    cache = make_cache()
    await cache.put("what is the refund window", "policy_faq", "v1", "kb1", {"draft": {"answer": "ok"}, "evidence": []},
                     language="en", channel="web")
    got = await cache.get("what is the refund window", "policy_faq", "v1", "kb1", language="en", channel="web")
    assert got is not None and got["draft"]["answer"] == "ok"
