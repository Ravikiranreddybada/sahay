"""Semantic cache for *non-personal* answers.

Policy/FAQ questions repeat heavily ("refund time for lab test?") - at 1 lakh users the
top ~300 FAQ phrasings cover a large share of policy traffic. Serving them from cache cuts
p50 latency from seconds to milliseconds and removes LLM cost for those turns.

Hard rules (each prevents a real incident):
* Never cache a turn that used a tool result: it contains one user's data.
* The key includes prompt_version and kb_version: a policy update or prompt change must
  never be answered from the old cache.
* Cosine threshold is high (0.93); a near-miss returns a wrong-policy answer, which is worse
  than a cache miss.
Dev: in-process numpy. Prod: Redis with a vector index (RedisVL), same interface.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..obs import metrics
from ..rag.embed import Embedder

log = logging.getLogger("sahay.cache")

# D-2: only intents whose answer is pure policy/FAQ text, never tool-driven or per-user data.
# A previous, wider allow-list (lab_booking, claim_status, vaccination_journey, surgery_journey,
# consult_booking) relied solely on the graph's "not tool_results" check to keep per-user data
# out; narrowing this list removes that whole class of risk even if that check has a gap.
CACHEABLE_INTENTS = {"policy_faq", "refund_cancel"}


@dataclass
class _Entry:
    vec: np.ndarray
    namespace: str
    value: dict[str, Any]
    expires: float


class SemanticCache:
    def __init__(self, embedder: Embedder, threshold: float = 0.93, ttl_s: int = 3600, max_entries: int = 5000) -> None:
        self.e = embedder
        self.threshold = threshold
        self.ttl = ttl_s
        self.max = max_entries
        self.entries: list[_Entry] = []

    def _ns(self, intent: str, prompt_version: str, kb_version: str, *, language: str = "en",
            tenant: str = "default", channel: str = "web") -> str:
        # A WhatsApp answer has no citations UI and a Hinglish phrasing is not the same
        # question as its English counterpart: each is its own namespace.
        return f"{intent}|{prompt_version}|{kb_version}|{language}|{tenant}|{channel}"

    async def get(self, query: str, intent: str, prompt_version: str, kb_version: str, *, language: str = "en",
                   tenant: str = "default", channel: str = "web") -> dict[str, Any] | None:
        if intent not in CACHEABLE_INTENTS or not self.entries:
            return None
        ns = self._ns(intent, prompt_version, kb_version, language=language, tenant=tenant, channel=channel)
        now = time.time()
        self.entries = [x for x in self.entries if x.expires > now]
        cands = [x for x in self.entries if x.namespace == ns]
        if not cands:
            metrics.CACHE.labels("miss").inc()
            return None
        q = self.e.embed([query])[0]
        sims = np.array([float(x.vec @ q) for x in cands])
        i = int(sims.argmax())
        if sims[i] >= self.threshold:
            metrics.CACHE.labels("hit").inc()
            return {**cands[i].value, "cache_similarity": round(float(sims[i]), 3)}
        metrics.CACHE.labels("miss").inc()
        return None

    async def put(self, query: str, intent: str, prompt_version: str, kb_version: str, value: dict[str, Any],
                   *, tool_results: list[Any] | None = None, language: str = "en", tenant: str = "default",
                   channel: str = "web") -> None:
        if intent not in CACHEABLE_INTENTS:
            return
        if tool_results:
            # hard check at the cache layer: a turn that touched a tool is per-user data, even
            # if the caller's own guard (the graph's "not tool_results" check) has a gap.
            log.warning("cache put rejected: turn used %d tool result(s), intent=%s", len(tool_results), intent)
            return
        if len(self.entries) >= self.max:
            self.entries.pop(0)
        ns = self._ns(intent, prompt_version, kb_version, language=language, tenant=tenant, channel=channel)
        self.entries.append(_Entry(self.e.embed([query])[0], ns, value, time.time() + self.ttl))
