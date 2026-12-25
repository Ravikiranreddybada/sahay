"""Transactional shared pgvector + Postgres FTS index."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

import numpy as np

from .artifacts import artifact_version
from .chunker import Chunk
from .embed import Embedder, embed_query
from .index import Hit


class PostgresHybridIndex:
    def __init__(self, pool: Any, embedder: Embedder) -> None:
        self.pool = pool
        self.embedder = embedder
        self.kb_version = ""

    async def replace(self, chunks: list[Chunk]) -> str:
        """Replace all rows in one transaction so readers see one complete version."""
        vectors = self.embedder.embed([chunk.embed_text for chunk in chunks]) if chunks else np.zeros((0, self.embedder.dim))
        version = artifact_version(chunks, embedder_id=self.embedder.id)
        async with self.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(481018)")
                await conn.execute("DELETE FROM rag_chunks")
                for chunk, vector in zip(chunks, vectors, strict=True):
                    await conn.execute(
                        """INSERT INTO rag_chunks (chunk_id, doc_id, kb_version, embedding, search_document, chunk_json)
                           VALUES (%s, %s, %s, %s::vector, to_tsvector('simple', %s), %s::jsonb)""",
                        (chunk.id, chunk.doc_id, version, _vector_literal(vector), chunk.embed_text,
                         json.dumps(asdict(chunk), ensure_ascii=False)),
                    )
                await conn.execute(
                    """INSERT INTO rag_index_meta (singleton, kb_version, embedder_id, published_at)
                       VALUES (TRUE, %s, %s, now())
                       ON CONFLICT (singleton) DO UPDATE SET kb_version=EXCLUDED.kb_version,
                         embedder_id=EXCLUDED.embedder_id, published_at=EXCLUDED.published_at""",
                    (version, self.embedder.id),
                )
        self.kb_version = version
        return version

    async def current_version(self) -> str:
        async with self.pool.connection() as conn:
            cursor = await conn.execute("SELECT kb_version FROM rag_index_meta WHERE singleton=TRUE")
            row = await cursor.fetchone()
        self.kb_version = row[0] if row else ""
        return self.kb_version

    async def search(self, query: str, top_k: int = 5, candidates: int = 20, intent: str | None = None) -> list[Hit]:
        vector = embed_query(self.embedder, query)
        async with self.pool.connection() as conn:
            cursor = await conn.execute(
                """SELECT chunk_json, (1 - (embedding <=> %s::vector)) +
                          ts_rank(search_document, websearch_to_tsquery('simple', %s)) AS score
                   FROM rag_chunks WHERE search_document @@ websearch_to_tsquery('simple', %s)
                      OR embedding <=> %s::vector < 0.8
                   ORDER BY score DESC LIMIT %s""",
                (_vector_literal(vector), query, query, _vector_literal(vector), min(candidates, top_k)),
            )
            rows = await cursor.fetchall()
        return [Hit(Chunk(**row[0]), float(row[1]), None, None) for row in rows[:top_k]]


def _vector_literal(vector: Any) -> str:
    return "[" + ",".join(f"{float(value):.8g}" for value in vector) + "]"
