"""One retrieval index per organisation.

An organisation's index holds its own documents and the shared medical documents, and nothing
else. Another organisation's text is not filtered out of a ranking: it was never in the index.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..rag.chunker import Chunk
from ..rag.embed import Embedder
from ..rag.index import HybridIndex
from .catalog import ORGS


def build_indexes(kb_dir: Path, embedder: Embedder | None = None, reranker: Any = None) -> dict[str, HybridIndex]:
    shared = _chunks(kb_dir / "shared")
    out: dict[str, HybridIndex] = {}
    for org_id in ORGS:
        index = HybridIndex(embedder, reranker=reranker)
        index.build([*_chunks(kb_dir / "orgs" / org_id), *shared])
        out[org_id] = index
    return out


def _chunks(folder: Path) -> list[Chunk]:
    """Read a folder with the same version and effective-date rules as the main knowledge base."""
    reader = HybridIndex()
    reader.load_dir(folder)
    return reader.chunks


def documents(index: HybridIndex) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for chunk in index.chunks:
        entry = found.setdefault(chunk.doc_id, {
            "doc_id": chunk.doc_id, "title": chunk.title, "version": chunk.doc_version, "review_by": chunk.review_by,
            "stale": chunk.is_stale(), "sections": [], "shared": chunk.doc_id.startswith(("medlineplus_", "consultations")),
        })
        entry["sections"].append({"id": chunk.id, "heading": chunk.heading_path, "text": chunk.text})
    return sorted(found.values(), key=lambda d: (d["shared"], d["title"]))
