# Source: Sahay — what's missing (SDE / Amazon lens)

Pasted by the user on 2026-11-26. Kept verbatim as the source for Phase 5 work orders,
the same way `audit-v2-source.md` is the source for Phases 0-4.

Rule for every item: build it, measure it, then add the real number to `source/projects/sahay.md`.
Never put a number on the resume before it is measured.

---

## P0: fix these first (they cost you the most)

### 1. "Designed to serve 1 lakh daily users" is unproven
- **Gap:** It is an architecture target with no measurement behind it.
- **Build:** k6 or Locust load test, mock LLM with a fixed-latency stub first, then a smaller real-LLM run.
- **Capture:** concurrent sessions, turns/sec, p50/p95/p99 orchestration latency, Redis lock contention, Postgres checkpoint write latency, bottleneck found and fixed.
- **Unlocks:** a backed throughput claim with headroom math against 1 lakh/day (~1.2 users/sec average).

### 2. No Java anywhere
- **Gap:** JD lists C/C++, Python or Java; everything shipped is Python/TypeScript.
- **Build:** rewrite one MCP server (orders or vaccination reminders) in Java 21 + Spring Boot, JUnit tests, same hub/idempotency/auth contract.
- **Capture:** tool count, test count, p95 latency vs the Python version.

### 3. Fault-tolerance claims are untested
- **Gap:** retries/circuit breaker/graceful degradation claimed, never exercised under failure.
- **Build:** chaos tests in CI: kill Postgres mid-turn, drop Redis, MCP timeout, LLM 500/hang. Assert checkpoint resume, breaker opens, fallback answer, no duplicate write.
- **Capture:** failure-mode count, recovery time, zero duplicate writes across N injected failures.

### 4. Real AWS deployment isn't shown
- **Gap:** Terraform exists, but the live demo is on Vercel; no bullet says the backend runs on AWS.
- **Build:** `terraform apply` a real stack (ECS Fargate or EKS, RDS Postgres, ElastiCache Redis, ALB). Tear down after if cost is an issue; keep screenshots/plan output.
- **Capture:** services deployed, idle cost/month, cold start time.

---

## P1: strong additions

### 5. CI only, no CD
- **Build:** image build -> ECR -> staging -> golden-set smoke test -> promote, auto-rollback on gate failure.

### 6. Thin data-layer performance story
- **Build:** indexes on checkpoint/outbox tables, PgBouncer, retention/partition policy, before/after EXPLAIN ANALYZE.
- **Capture:** checkpoint write p95, table growth per 1k conversations, query time before/after.

### 7. Hybrid RAG has no retrieval metrics
- **Build:** labelled retrieval set (100-200 queries), compare BM25 alone / dense alone / RRF.
- **Capture:** recall@5, MRR, retrieval p95, index size.

### 8. The ₹2.3/conversation figure needs its method
- **Build:** cost dashboard derived from logged tokens per model tier, semantic-cache hit rate, cheap-model fallback share.

---

## P2: polish and interview ammunition

9. Real users or a pilot: users, sessions, WhatsApp messages delivered, one outcome.
10. Queue-based reminders: SQS or durable job queue with exactly-once semantics; delivered count and retries.
11. Rate limiting under abuse: load-test the Redis Lua limiter; block accuracy and overhead per request.
12. README for interviewers: architecture diagram, sequence diagram of one write action (human-in-the-loop confirm + idempotency key), trade-offs, how to run it.
13. Explain the DSA: complexity of RRF merging, BM25 index, PII checksum validation (Luhn/Verhoeff), LangGraph bounded loop.

---

## Suggested week
Day 1 load test (1). Days 2-3 Java/Spring Boot (2). Day 4 chaos tests (3). Day 5 Terraform apply (4) + CD (5).
Day 6 retrieval metrics (7) + cost method (8). Day 7 README, update `source/projects/sahay.md` with real numbers.
