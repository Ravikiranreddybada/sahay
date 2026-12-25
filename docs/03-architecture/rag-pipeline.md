# RAG Pipeline

```mermaid
flowchart LR
  MD[SOP markdown<br/>frontmatter: doc_id, version,<br/>effective_date, review_by, intents] --> V{latest version<br/>per doc_id?}
  V -- superseded --> X[dropped at index time]
  V -- latest --> CH[Structure-aware chunker<br/>heading path, lists/tables whole,<br/>≤110 words, 1-sentence overlap]
  CH --> H[content hash]
  H -->|changed only| E[Embedder]
  E --> VI[(vector index)]
  CH --> BM[(BM25 index)]
  Q[search_query + intent] --> BM & VI
  BM --> RRF[RRF fusion k=60<br/>relative cut-offs]
  VI --> RRF
  RRF --> RR[feature rerank:<br/>intent prior ×1.25, heading match ×1.1,<br/>stale ×0.92, ≤3 chunks/doc]
  RR --> EV[top-k evidence<br/>with stale flag]
```

## Design choices
| Choice | Why | Failure it prevents |
|---|---|---|
| Heading-path in chunk text | Cheapest context injection: "Refund > Lab tests" disambiguates "5-7 days" | Right number, wrong product |
| Lists/tables never split | Timelines and document lists live in lists | Half a document checklist |
| Version gate at index time | Only latest `version` per `doc_id` is indexed | v1 policy (10-14 days) retrieved instead of v2 (5-7 days) |
| `review_by` stale flag | Soft penalty + explicit warning to user | Silently serving expired policy |
| Content-hash incremental embed | Only changed chunks are re-embedded | Re-embed cost; mixed embedding spaces |
| Embedder id recorded | Changing model forces full re-embed | "Stale embeddings": old vectors from a different model |
| BM25 + dense + RRF | Ids/drug names need lexical; paraphrase needs dense | "my kid's jab" vs "HbA1c" |
| Relative cut-offs before RRF | RRF rewards appearing in both lists, even low ranks | Noise chunk beats the right chunk (see incident INC-001) |
| Diversity cap 3/doc | Context budget is shared | 5 chunks of one doc crowd out the second relevant doc |
| Min score → abstain | No evidence → no LLM call → no hallucination (a suspected injection gets a refusal) | Confident answer from irrelevant text |

## Top-k reasoning
`top_k=5` with a 6k-token budget: typical chunk ≈ 90-150 tokens, so 5 chunks ≈ 600 tokens — retrieval
is not the budget pressure; tool results and history are. We keep k small because each extra
irrelevant chunk measurably increases the chance the model cites the wrong section (precision
matters more than recall once recall@5 ≥ 0.95 on the golden set).

## Knowledge base and measured retrieval (2026-12-11)
20 synthetic documents, 79 chunks (`backend/data/kb/`). Benchmark: 81 labelled questions in
`evals/retrieval_bench.yaml` (59 English, 10 Hindi, 12 Hinglish), run with `python -m evals.retrieval_benchmark`.

| Retriever | recall@1 | recall@5 | MRR@5 | Median per query |
|---|---|---|---|---|
| Hashed words (default without a key) | 0.35 | 0.58 | 0.42 | under 1 ms |
| gemini-embedding-2, 1024 dimensions (2026-12-25, the free demo) | 0.59 | 0.93 | 0.72 | 404 ms (network) |
| bge-m3 | 0.58 | 0.90 | 0.70 | 108 ms (CPU) |
| bge-m3 + bge-reranker-v2-m3 | 0.88 | 0.94 | 0.90 | 3.1 s (CPU) |

- By language with the reranker, recall@5: English 1.0, Hindi 1.0 (only 10 questions), **Hinglish 0.58** (still weak).
  Hashing finds no Hindi question at all.
- The questions were written by the author of the documents, after reading them. Read the numbers as a comparison
  between retrievers, not as quality on real user questions.
- **Hosted embeddings (2026-12-25):** recall@5 with `gemini-embedding-2` is English 0.92, Hindi 1.0 (10 questions) and Hinglish 0.92 (12 questions). It needs no
  model server, so the demo uses it: `SAHAY_GEMINI_EMBEDDING_MODEL=gemini-embedding-2`. It adds about 0.4 s to each search. The free tier allows about
  100 texts a minute, so the benchmark needs `--per-minute`. Document vectors are built once with `python -m sahay.rag.ship_vectors gemini-embedding-2` and kept in `backend/data/embeddings.sqlite`, so a start makes no calls. Run it again after a change in `data/kb`; a test fails if you forget.
- The golden gate passes on hashed words and on bge-m3. The free demo has no model servers, so it uses the hosted embeddings and no reranker. Reranker
  latency was measured on CPU only.
- Settings: `SAHAY_TEI_ENDPOINT`, `SAHAY_RERANKER_ENDPOINT`, `SAHAY_TEI_TIMEOUT_S` and `SAHAY_RERANKER_TIMEOUT_S`
  (both 3 s; a CPU reranker needs more). If the embedder does not answer at startup the app indexes with hashed words
  and logs a warning, so two vector spaces are never mixed. The semantic cache needs similarity of at least 0.97 with a
  neural embedder, because bge-m3 puts questions with different answers as close as 0.92.

## Production path 🧭
- Embeddings: Voyage/Cohere (multilingual for Hinglish), stored in pgvector with HNSW (`m=16, ef_construction=64`).
- Reranker: cross-encoder on top-20 behind a flag; adopt only if eval shows ≥ +3 pts answer accuracy for ≤ +150 ms p95.
- Ingestion via SQS worker on S3 upload events; `kb_version` = hash of indexed chunk hashes, part of the cache key.


## Evidence to answer

```mermaid
flowchart LR
  RRF["Ranked policy chunks"] --> Evidence["Version-gated evidence"]
  Tool["Member-scoped tool results"] --> Draft["Draft answer"]
  Evidence --> Draft
  Tool --> Verify{"Deterministic verifier"}
  Evidence --> Verify
  Draft --> Verify
  Verify -->|Pass| Final["Answer with sources"]
  Verify -->|Fail with retry budget| Draft
  Verify -->|Fail after retry budget| Abstain["Abstain or offer handoff"]
```
