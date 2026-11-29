-- Shared, versioned retrieval index. Aurora PostgreSQL installs pgvector where
-- available; the in-memory HybridIndex remains the offline/development backend.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS rag_chunks (
  chunk_id TEXT PRIMARY KEY,
  doc_id TEXT NOT NULL,
  kb_version TEXT NOT NULL,
  embedding VECTOR(1024) NOT NULL,
  search_document TSVECTOR NOT NULL,
  chunk_json JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS rag_chunks_embedding_hnsw
  ON rag_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS rag_chunks_search_gin
  ON rag_chunks USING gin (search_document);

CREATE TABLE IF NOT EXISTS rag_index_meta (
  singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
  kb_version TEXT NOT NULL,
  embedder_id TEXT NOT NULL,
  published_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
