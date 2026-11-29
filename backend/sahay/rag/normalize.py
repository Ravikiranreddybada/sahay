"""Optional query normalizer for Hinglish and Indic retrieval text."""

from __future__ import annotations

import httpx


class QueryNormalizer:
    def __init__(self, endpoint: str | None, *, timeout_s: float = 1.0,
                 client: httpx.AsyncClient | None = None) -> None:
        self.endpoint = endpoint.rstrip("/") if endpoint else None
        self.timeout_s, self.client = timeout_s, client

    async def normalize(self, query: str) -> str:
        if not self.endpoint:
            return query
        try:
            if self.client:
                response = await self.client.post(f"{self.endpoint}/normalize", json={"text": query}, timeout=self.timeout_s)
            else:
                async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                    response = await client.post(f"{self.endpoint}/normalize", json={"text": query})
            response.raise_for_status()
            normalized = response.json().get("text")
            return normalized.strip() if isinstance(normalized, str) and normalized.strip() else query
        except (httpx.HTTPError, ValueError, AttributeError):
            return query
