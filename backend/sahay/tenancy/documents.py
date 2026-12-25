"""The documents of a live client: added as a draft, read by a person, then used in answers.

Only the text of approved documents can be found by a search. On PostgreSQL a search reads the best
candidates of this client's rows and ranks them with the same code as the demo, so the memory of a
process does not grow with the number of clients.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections import OrderedDict
from dataclasses import asdict
from datetime import date
from typing import Any

import numpy as np
import yaml

from ..rag.chunker import Chunk, chunk_document
from ..rag.embed import Embedder, embed_query, normalize_terms
from ..rag.index import Hit, HybridIndex
from ..store import access_audit
from ..store.sql import SqlBackend, Statement

MAX_DOCUMENTS = 300
MAX_BODY = 200_000
CANDIDATES = 40  # from each side of the search, before the final ranking
_KEPT = 16  # small indexes kept in memory on a laptop without PostgreSQL


class DocumentError(ValueError):
    """The text is safe to show."""


def _chunks(row: dict[str, Any]) -> list[Chunk]:
    # Our own header comes first, so a header inside the client's text is only text.
    head = yaml.safe_dump({"title": row["title"], "version": str(row["version"]), "review_by": row["review_by"]}, allow_unicode=True)
    return chunk_document(row["doc_id"], f"---\n{head}---\n{row['body']}")


def _vector(values: Any) -> str:
    return "[" + ",".join(f"{float(v):.8g}" for v in values) + "]"


def _audit(actor: str, doc_id: str, action: str) -> Statement:
    return access_audit.INSERT, access_audit.event(actor=actor, subject=doc_id, action=f"document.{action}", scope="documents",
                                                   outcome="allowed")


class ClientDocuments:
    def __init__(self, sql: SqlBackend, embedder: Embedder, reranker: Any = None) -> None:
        self.sql, self.embedder, self.reranker = sql, embedder, reranker
        self._small: OrderedDict[tuple[str, str], HybridIndex] = OrderedDict()

    # --- the shelf ------------------------------------------------------------------------
    async def everything(self, org_id: str) -> list[dict[str, Any]]:
        return await self.sql.fetch(
            "domain", "SELECT doc_id, title, body, status, version, review_by, created_at, updated_at FROM org_documents "
            "WHERE org_id=? ORDER BY status DESC, title", (org_id,))

    async def passage(self, org_id: str, chunk_id: str) -> Chunk | None:
        """One approved passage of this client, for a person who wants to read the source of an answer."""
        rows = await self.sql.fetch("domain", "SELECT * FROM org_documents WHERE org_id=? AND doc_id=? AND status='approved'",
                                    (org_id, chunk_id.partition("#")[0]))
        return next((c for row in rows for c in _chunks(row) if c.id == chunk_id), None)

    async def add(self, org_id: str, actor: str, *, title: str, body: str, review_by: date) -> str:
        if len(await self.sql.fetch("domain", "SELECT doc_id FROM org_documents WHERE org_id=?", (org_id,))) >= MAX_DOCUMENTS:
            raise DocumentError(f"You have {MAX_DOCUMENTS} documents. Delete one first.")
        doc_id, now = "doc-" + uuid.uuid4().hex[:12], time.time()
        if not _chunks({"doc_id": doc_id, "title": title, "version": 1, "review_by": review_by.isoformat(), "body": body}):
            raise DocumentError("This document has no text.")
        await self.sql.transaction("domain", [
            ("INSERT INTO org_documents (org_id, doc_id, title, body, status, version, review_by, created_by, decided_by, created_at, updated_at) "
             "VALUES (?,?,?,?,'draft',1,?,?,NULL,?,?)", (org_id, doc_id, title, body, review_by.isoformat(), actor, now, now)),
            _audit(actor, doc_id, "add")])
        return doc_id

    async def approve(self, org_id: str, actor: str, doc_id: str) -> bool:
        rows = await self.sql.fetch("domain", "SELECT * FROM org_documents WHERE org_id=? AND doc_id=?", (org_id, doc_id))
        if not rows:
            return False
        await self.sql.transaction("domain", [
            ("UPDATE org_documents SET status='approved', decided_by=?, updated_at=? WHERE org_id=? AND doc_id=?",
             (actor, time.time(), org_id, doc_id)),
            *await self._index(rows[0]), _audit(actor, doc_id, "approve")])
        return True

    async def remove(self, org_id: str, actor: str, doc_id: str) -> bool:
        gone: list[Statement] = [("DELETE FROM org_documents WHERE org_id=? AND doc_id=?", (org_id, doc_id))]
        if self.sql.dialect == "postgres":
            gone.append(("DELETE FROM org_chunks WHERE org_id=? AND doc_id=?", (org_id, doc_id)))
        return (await self.sql.transaction("domain", [*gone, _audit(actor, doc_id, "delete")]))[0] == 1

    async def _index(self, row: dict[str, Any]) -> list[Statement]:
        """The search rows of one document. They are saved in the same transaction as the approval."""
        if self.sql.dialect != "postgres":
            return []
        chunks = _chunks(row)
        vectors = await asyncio.to_thread(self.embedder.embed, [c.embed_text for c in chunks])
        if not all(v.any() for v in vectors):
            raise DocumentError("The document could not be prepared for search. Try again in a minute.")
        return [("DELETE FROM org_chunks WHERE org_id=? AND doc_id=?", (row["org_id"], row["doc_id"])), *(
            ("INSERT INTO org_chunks (org_id, chunk_id, doc_id, embedder_id, embedding, search_document, chunk_json) "
             "VALUES (?,?,?,?,?::vector,to_tsvector('simple', ?),?::jsonb) ON CONFLICT (org_id, chunk_id) DO NOTHING",
             (row["org_id"], c.id, c.doc_id, self.embedder.id, _vector(v), " ".join(normalize_terms(c.embed_text)),
              json.dumps(asdict(c), ensure_ascii=False))) for c, v in zip(chunks, vectors, strict=True))]

    async def reindex(self, org_id: str) -> int:
        """Needed after a change of the embedding model: vectors of two models cannot be compared."""
        rows = await self.sql.fetch("domain", "SELECT * FROM org_documents WHERE org_id=? AND status='approved'", (org_id,))
        for row in rows:
            await self.sql.transaction("domain", await self._index(row))
        return len(rows)

    # --- search ---------------------------------------------------------------------------
    async def search(self, org_id: str, query: str, *, top_k: int = 5, candidates: int = 20, intent: str | None = None) -> list[Hit]:
        index = await (self._candidates(org_id, query) if self.sql.dialect == "postgres" else self._whole(org_id))
        return await asyncio.to_thread(index.search, query, top_k=top_k, candidates=candidates, intent=intent)

    async def _candidates(self, org_id: str, query: str) -> HybridIndex:
        vector = _vector(await asyncio.to_thread(embed_query, self.embedder, query))
        words = " | ".join(sorted({"".join(ch for ch in w if ch.isalnum()) for w in normalize_terms(query)} - {""}))
        mine = "org_id=? AND embedder_id=?"
        rows = await self.sql.fetch(
            "domain", f"SELECT chunk_json, embedding::text AS embedding FROM org_chunks WHERE org_id=? AND chunk_id IN ("
            f"(SELECT chunk_id FROM org_chunks WHERE {mine} ORDER BY embedding <=> ?::vector LIMIT {CANDIDATES}) UNION "
            f"(SELECT chunk_id FROM org_chunks WHERE {mine} AND search_document @@ to_tsquery('simple', ?) "
            f"ORDER BY ts_rank(search_document, to_tsquery('simple', ?)) DESC LIMIT {CANDIDATES}))",
            (org_id, org_id, self.embedder.id, vector, org_id, self.embedder.id, words, words))
        vectors = np.array([json.loads(row["embedding"]) for row in rows], dtype=np.float32)
        return HybridIndex.of([Chunk(**row["chunk_json"]) for row in rows], vectors, self.embedder, self.reranker)

    async def _whole(self, org_id: str) -> HybridIndex:
        rows = [r for r in await self.everything(org_id) if r["status"] == "approved"]
        key = org_id, "|".join(f"{r['doc_id']}.{r['updated_at']}" for r in rows)
        index = self._small.get(key)
        if index is None:
            index = HybridIndex(self.embedder, reranker=self.reranker)
            await asyncio.to_thread(index.build, [c for r in rows for c in _chunks(r)])
        self._small[key] = index
        self._small.move_to_end(key)
        while len(self._small) > _KEPT:
            self._small.popitem(last=False)
        return index
