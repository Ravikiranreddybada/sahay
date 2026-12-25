"""The embedder that the settings name. The app and the retrieval benchmark use the same one."""

from __future__ import annotations

import os
import shutil

from ..config import Settings
from .embed import Embedder
from .gemini_embed import GeminiEmbedder
from .tei_client import TEIEmbedder


def dense_embedder(s: Settings, *, timeout_s: float | None = None, batch_timeout_s: float = 60.0) -> Embedder | None:
    """None means the built-in hashing embedder. Your own server wins over the hosted one."""
    wait = timeout_s or s.tei_timeout_s
    if s.tei_endpoint:
        return TEIEmbedder(s.tei_endpoint, model=s.tei_model, timeout_s=wait, batch_timeout_s=batch_timeout_s, hashing_fallback=False)
    if not s.gemini_embedding_model:
        return None
    if s.platform_live:
        raise RuntimeError("SAHAY_GEMINI_EMBEDDING_MODEL is not for a live client platform: client text must not go through Sahay's own key")
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("SAHAY_GEMINI_EMBEDDING_MODEL needs GEMINI_API_KEY")
    kept, shipped = s.data_dir / "embeddings.sqlite", s.kb_dir.parent / "embeddings.sqlite"
    if shipped.exists() and not kept.exists():  # see ship_vectors.py
        kept.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(shipped, kept)
    return GeminiEmbedder(s.gemini_embedding_model, key, keep_in=kept, timeout_s=wait)
