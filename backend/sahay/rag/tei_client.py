"""TEI-compatible dense embedding client.

By default a failed call is answered by the hashing embedder. The app turns that off: vectors from
two embedders do not share a space, so a failed row is left at zero (it matches nothing, and
keyword search carries the query) and the index re-embeds it on the next build.
"""

from __future__ import annotations

import logging

import httpx
import numpy as np

from .embed import Embedder, HashingEmbedder

log = logging.getLogger("sahay.rag")


class TEIEmbedder:
    def __init__(self, endpoint: str, *, model: str = "bge-m3", timeout_s: float = 2.0,
                 fallback: Embedder | None = None, client: httpx.Client | None = None,
                 hashing_fallback: bool = True, batch_size: int = 16, batch_timeout_s: float = 60.0) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.id = f"tei:{model}"
        self.fallback = fallback or HashingEmbedder()
        self.dim = self.fallback.dim
        self.hashing_fallback = hashing_fallback
        self.batch_size = batch_size
        self.timeout_s, self.batch_timeout_s = timeout_s, batch_timeout_s
        self._client = client or httpx.Client(timeout=timeout_s)

    def _request(self, texts: list[str]) -> np.ndarray:
        # indexing many chunks is slower than embedding one query and nobody is waiting on it
        timeout = self.timeout_s if len(texts) == 1 else self.batch_timeout_s
        response = self._client.post(f"{self.endpoint}/embed", json={"inputs": texts}, timeout=timeout)
        response.raise_for_status()
        vectors = np.asarray(response.json(), dtype=np.float32)
        if vectors.ndim != 2 or vectors.shape[0] != len(texts) or vectors.shape[1] != self.dim:
            raise ValueError("TEI returned an invalid embedding matrix")
        return vectors

    def embed(self, texts: list[str]) -> np.ndarray:
        try:
            batches = [self._request(texts[i:i + self.batch_size]) for i in range(0, len(texts), self.batch_size)]
            vectors = np.concatenate(batches) if batches else np.zeros((0, self.dim), dtype=np.float32)
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            log.warning("embedding server failed: %s", type(exc).__name__)
            if self.hashing_fallback:
                return self.fallback.embed(texts)
            return np.zeros((len(texts), self.dim), dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.maximum(norms, 1e-12)
