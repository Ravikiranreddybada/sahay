-- Search over each client's approved documents. The vector has no fixed size, because the size depends on the
-- embedding model. A client has few documents, so the search scans that client's rows only and needs no vector index.
CREATE TABLE IF NOT EXISTS org_chunks (org_id TEXT NOT NULL, chunk_id TEXT NOT NULL, doc_id TEXT NOT NULL, embedder_id TEXT NOT NULL, embedding VECTOR NOT NULL, search_document TSVECTOR NOT NULL, chunk_json JSONB NOT NULL, PRIMARY KEY (org_id, chunk_id));
CREATE INDEX IF NOT EXISTS org_chunks_doc_idx ON org_chunks (org_id, doc_id);
