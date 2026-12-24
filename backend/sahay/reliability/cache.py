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

import asyncio
import hashlib
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..obs import metrics
from ..rag.embed import Embedder, embed_query

# order_status is absent on purpose: its answer is always live, per-user data.
CACHEABLE_INTENTS = {"policy_faq", "refund_cancel"}


@dataclass
class _Entry:
    vec: np.ndarray
    namespace: str
    value: dict[str, Any]
    expires: float
    query_key: str


def cache_threshold(configured: float, embedder_id: str) -> float:
    """Neural similarities run much higher than hashed ones: two questions with different answers
    reached 0.92 on bge-m3, so a cached answer needs a closer match there."""
    return configured if embedder_id.startswith("hashing") else max(configured, 0.97)


class SemanticCache:
    def __init__(self, embedder: Embedder, threshold: float = 0.93, ttl_s: int = 3600, max_entries: int = 5000) -> None:
        self.e = embedder
        self.threshold = threshold
        self.ttl = ttl_s
        self.max = max_entries
        self.entries: list[_Entry] = []
        self._flights: dict[str, asyncio.Lock] = {}

    @staticmethod
    def _query_key(query: str) -> str:
        normalized = " ".join(query.casefold().split())
        return hashlib.sha256(normalized.encode()).hexdigest()

    @asynccontextmanager
    async def single_flight(self, query: str):
        key = self._query_key(query)
        lock = self._flights.setdefault(key, asyncio.Lock())
        async with lock:
            yield
        if not lock.locked():
            self._flights.pop(key, None)

    def _ns(
        self,
        intent: str,
        prompt_version: str,
        kb_version: str,
        language: str = "en",
        tenant: str = "default",
        channel: str = "web",
    ) -> str:
        embedder_id = getattr(getattr(self, "e", None), "id", "unknown")
        return f"{tenant}|{language}|{channel}|{intent}|{prompt_version}|{kb_version}|{embedder_id}"

    async def get(
        self, query: str, intent: str, prompt_version: str, kb_version: str, *,
        language: str = "en", tenant: str = "default", channel: str = "web",
    ) -> dict[str, Any] | None:
        if intent not in CACHEABLE_INTENTS or not self.entries:
            return None
        ns = self._ns(intent, prompt_version, kb_version, language, tenant, channel)
        now = time.time()
        self.entries = [x for x in self.entries if x.expires > now]
        query_key = self._query_key(query)
        recent = [x for x in self.entries[-128:] if x.namespace == ns]
        exact = [x for x in recent if x.query_key == query_key]
        cands = exact or recent
        if not cands:
            metrics.CACHE.labels("miss").inc()
            return None
        loop = asyncio.get_running_loop()
        q = await loop.run_in_executor(None, embed_query, self.e, query)
        sims = await loop.run_in_executor(None, _score, cands, q)
        i = int(np.argmax(sims))
        if sims[i] >= self.threshold:
            metrics.CACHE.labels("hit").inc()
            return {**cands[i].value, "cache_similarity": round(float(sims[i]), 3)}
        metrics.CACHE.labels("miss").inc()
        return None

    async def put(
        self,
        query: str,
        intent: str,
        prompt_version: str,
        kb_version: str,
        value: dict[str, Any],
        *,
        shared: bool = False,
        language: str = "en",
        tenant: str = "default",
        channel: str = "web",
    ) -> None:
        if intent not in CACHEABLE_INTENTS or not shared:
            return
        if len(self.entries) >= self.max:
            self.entries.pop(0)
        namespace = self._ns(intent, prompt_version, kb_version, language, tenant, channel)
        vec = await asyncio.get_running_loop().run_in_executor(None, embed_query, self.e, query)
        self.entries.append(_Entry(vec, namespace, value, time.time() + self.ttl, self._query_key(query)))


def _score(entries: list[_Entry], query: np.ndarray) -> np.ndarray:
    return np.array([float(entry.vec @ query) for entry in entries])
