"""TEI-compatible dense embedding client with a deterministic offline fallback."""

from __future__ import annotations

from typing import Any

import httpx
import numpy as np

from .embed import Embedder, HashingEmbedder


class TEIEmbedder:
    def __init__(self, endpoint: str, *, model: str = "bge-m3", timeout_s: float = 2.0,
                 fallback: Embedder | None = None, client: httpx.Client | None = None) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.id = f"tei:{model}"
        self.fallback = fallback or HashingEmbedder()
        self.dim = self.fallback.dim
        self._client = client or httpx.Client(timeout=timeout_s)

    def embed(self, texts: list[str]) -> np.ndarray:
        try:
            response = self._client.post(f"{self.endpoint}/embed", json={"inputs": texts})
            response.raise_for_status()
            vectors = np.asarray(response.json(), dtype=np.float32)
            if vectors.ndim != 2 or vectors.shape[0] != len(texts) or vectors.shape[1] != self.dim:
                raise ValueError("TEI returned an invalid embedding matrix")
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            self.dim = int(vectors.shape[1])
            return vectors / np.maximum(norms, 1e-12)
        except (httpx.HTTPError, ValueError, TypeError):
            return self.fallback.embed(texts)
