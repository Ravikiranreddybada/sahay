"""TEI-compatible cross-encoder reranker with a bounded synchronous HTTP call."""

from __future__ import annotations

import httpx


class TEIReranker:
    def __init__(self, endpoint: str, *, timeout_s: float = 1.0, client: httpx.Client | None = None) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.client = client or httpx.Client(timeout=timeout_s)

    def score(self, query: str, documents: list[str]) -> list[float]:
        response = self.client.post(f"{self.endpoint}/rerank", json={"query": query, "texts": documents})
        response.raise_for_status()
        data = response.json()
        if isinstance(data, dict):  # the bundled model server wraps the list: {"scores": [...]}
            data = data["scores"]
        if isinstance(data, list) and data and isinstance(data[0], dict):
            scores = [0.0] * len(documents)
            for row in data:
                scores[int(row["index"])] = float(row["score"])
            return scores
        scores = [float(value) for value in data]
        if len(scores) != len(documents):
            raise ValueError("reranker returned the wrong number of scores")
        return scores
