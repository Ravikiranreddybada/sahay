# Phase 5 — SDE / Amazon interview proof points

Goal: turn every unproven claim on the resume into a measured number, and close the Java gap.
Source: [sde-gaps-source.md](sde-gaps-source.md). Rules: [agent-protocol.md](agent-protocol.md).
Work-order fields are the same as phase-0: **Type**, **Depends**, **Files**, **Target**, **Tests**, **Verify**.
No number goes in `source/projects/sahay.md` until the matching `verify.sh SDE-n` row has real evidence.

Order: SDE-1, SDE-2, SDE-3, SDE-4, SDE-5, SDE-6, SDE-7, SDE-8, SDE-9, SDE-10, SDE-11, SDE-12, SDE-13.

---

## SDE-1 — Load test the "1 lakh daily users" claim
- **Type:** MIXED. **Depends:** none. **Gap:** 1. **Files:** new `backend/loadtest/locustfile.py` (or k6 script `backend/loadtest/chat.js`), stub LLM client `backend/loadtest/stub_llm.py`, `backend/loadtest/README.md`, results file `docs/10-production-plan/loadtest-results.md`.
- **Target:** script drives concurrent chat sessions against the real orchestration path with a fixed-latency stub LLM (no external API cost), then a smaller run against the real LLM. Agent writes the harness and a dry-run proof it executes; the real run against a live staging stack is **human**.
- **Tests:** `test_sde1_stub_llm_latency_is_fixed`, `test_sde1_locustfile_imports_without_live_stack` (syntax/import check only).
- **Verify:** `verify.sh SDE-1` -> `PASS-LOCAL` until `loadtest-results.md` has concurrent sessions, turns/s, p50/p95/p99, and the bottleneck found.

## SDE-2 — Java 21 + Spring Boot MCP server (closes the Java gap)
- **Type:** MIXED. **Depends:** none. **Gap:** 2. **Files:** new `backend/mcp-java/` (Maven or Gradle project), `backend/mcp-java/src/main/java/.../OrdersController.java` (or vaccination reminders), `backend/mcp-java/src/test/java/...`, docs on how it plugs into `backend/sahay/mcp_servers/hub.py` with the same idempotency key and auth contract.
- **Target:** one MCP server (orders or reminders) rewritten in Java 21 + Spring Boot, same tool contract as the Python twin, JUnit tests for each tool, registered in the hub unchanged for callers.
- **Tests:** JUnit suite under `backend/mcp-java/src/test`, plus `backend/tests/test_sde2_java_server_contract.py` asserting the Java server answers the same tool schema as the Python one (hits a running instance; skips with a clear reason if the Java server is not up).
- **Verify:** `verify.sh SDE-2` -> `PASS-LOCAL` once `mvn test` (or `gradle test`) passes; real p95-vs-Python comparison is human evidence in `tracker.md`.

## SDE-3 — Chaos tests for the fault-tolerance claims
- **Type:** MIXED. **Depends:** none. **Gap:** 3. **Files:** new `backend/tests/test_sde3_chaos.py`, CI job `.github/workflows/chaos.yml` (or a step in `ci.yml`).
- **Target:** inject failures using the existing fakes/test doubles: Postgres down mid-turn, Redis drop, MCP timeout, LLM 500/hang. Assert: checkpoint resume works, breaker opens on repeated failure, a fallback answer is returned, no duplicate write happens.
- **Tests:** `test_sde3_postgres_down_mid_turn_resumes_from_checkpoint`, `test_sde3_redis_drop_falls_back_to_degraded_mode`, `test_sde3_mcp_timeout_returns_fallback_answer`, `test_sde3_llm_5xx_opens_breaker`, `test_sde3_no_duplicate_write_across_n_failures`.
- **Verify:** `verify.sh SDE-3` runs the suite (`PASS` if it passes against fakes). A real staging game day with measured recovery time is human evidence (pairs with DR-2).

## SDE-4 — Real AWS deployment
- **Type:** INFRA. **Depends:** I-1a..g, P0-B. **Gap:** 4. **Files:** `infra/terraform/*.tf` (already has ECS Fargate/RDS/ElastiCache/ALB from Phase 0/2), `docs/10-production-plan/aws-apply-evidence.md`.
- **Target:** `terraform apply` a real stack, confirm it serves one chat turn end to end, capture idle cost/month and cold start time, then tear down if cost matters.
- **Tests:** none (infra). Agent may only check the plan is clean: `terraform validate` and `terraform plan` output with 0 errors.
- **Verify:** `verify.sh SDE-4` -> `STATIC-OK` (validate/plan only). Real apply evidence goes in `aws-apply-evidence.md` and `tracker.md`; human only.

## SDE-5 — CI/CD to AWS with eval-gated promotion and rollback
- **Type:** MIXED. **Depends:** SDE-4, P0-F. **Gap:** 5. **Files:** `.github/workflows/cd.yml` (new), reuses `backend/evals/run_evals.py` as the gate.
- **Target:** build image -> push ECR -> deploy staging -> run golden-set smoke test -> promote to prod; auto-rollback if the eval gate or emergency-recall check fails.
- **Tests:** `test_sde5_cd_workflow_yaml_parses`, `test_sde5_cd_workflow_has_rollback_step` (static YAML checks, no real run).
- **Verify:** `verify.sh SDE-5` -> `STATIC-OK`. A real promote-then-rollback run is human evidence.

## SDE-6 — Data-layer performance story
- **Type:** MIXED. **Depends:** D-5, D-6. **Gap:** 6. **Files:** new migration `backend/migrations/015_*.sql` (indexes on checkpoint/outbox tables), PgBouncer config, retention/partition policy doc, `docs/10-production-plan/data-perf-results.md` (before/after EXPLAIN ANALYZE).
- **Target:** add the indexes, add PgBouncer, document the partition/retention policy, run EXPLAIN ANALYZE before and after on a real Postgres copy.
- **Tests:** `test_sde6_migration_applies_cleanly`, `test_sde6_indexes_exist_after_migration`.
- **Verify:** `verify.sh SDE-6` checks the migration file and index names. EXPLAIN ANALYZE numbers are human evidence (need a real Postgres copy).

## SDE-7 — Hybrid RAG retrieval metrics
- **Type:** LOCAL. **Depends:** none. **Gap:** 7. **Files:** new labelled set `backend/evals/retrieval_labels.yaml` (100-200 queries), new `backend/evals/retrieval_bench.py` computing recall@5 and MRR for BM25-only, dense-only, and RRF.
- **Target:** script runs all three retrieval modes against the labelled set and prints recall@5, MRR, p95 latency, index size for each; fails loudly if the labelled set is missing or too small.
- **Tests:** `test_sde7_retrieval_bench_runs_all_three_modes`, `test_sde7_rrf_recall_ge_bm25_and_dense_alone` (on the fixture set).
- **Verify:** `verify.sh SDE-7` runs `backend/evals/retrieval_bench.py` and requires it to print all three modes' metrics -> `PASS`.

## SDE-8 — Cost-per-conversation method
- **Type:** LOCAL. **Depends:** none. **Gap:** 8. **Files:** new `backend/sahay/obs/cost.py` (derives cost from logged tokens per model tier, semantic-cache hit rate, cheap-model fallback share), test `backend/tests/test_sde8_cost.py`.
- **Target:** a pure function/report that takes a window of trace records and returns ₹/conversation with its components (tokens cost, cache saving, tier mix) — reproducible from logs, not a hand-typed number.
- **Tests:** `test_sde8_cost_report_matches_hand_calculation` (fixture traces with a known expected cost), `test_sde8_cache_hit_rate_reduces_reported_cost`.
- **Verify:** `verify.sh SDE-8` -> `PASS`.

## SDE-9 — Real users / pilot evidence
- **Type:** MANUAL. **Depends:** none. **Gap:** 9. **Files:** `docs/10-production-plan/pilot-evidence.md` (agent creates the template only: users, sessions, WhatsApp messages delivered, one outcome).
- **Target:** human fills in real pilot numbers if any exist.
- **Verify:** `verify.sh SDE-9` -> `MANUAL`, checks only that the template file exists.

## SDE-10 — Queue-based reminders (exactly-once)
- **Type:** MIXED. **Depends:** R-4, R-5 (outbox). **Gap:** 10. **Files:** `backend/sahay/channels/reminders.py`, new SQS (or durable queue) integration, test `backend/tests/test_sde10_reminders_queue.py`.
- **Target:** move vaccine reminders onto a durable queue with exactly-once delivery semantics (dedup key = reminder id + due date); record delivered count and retries.
- **Tests:** `test_sde10_duplicate_enqueue_does_not_double_deliver`, `test_sde10_retry_count_recorded`.
- **Verify:** `verify.sh SDE-10` -> `PASS-LOCAL` against a fake queue; a real SQS run is human evidence.

## SDE-11 — Rate limiter under load
- **Type:** MIXED. **Depends:** R-2 (rate limiter). **Gap:** 11. **Files:** new `backend/loadtest/ratelimit.py` (drives the Redis Lua limiter directly), `docs/10-production-plan/ratelimit-results.md`.
- **Target:** load-test the limiter in isolation; measure block accuracy (false allow/deny rate) and overhead per request.
- **Tests:** `test_sde11_limiter_blocks_over_threshold`, `test_sde11_limiter_overhead_is_measured` (reports a number, not a hardcoded pass).
- **Verify:** `verify.sh SDE-11` -> `PASS-LOCAL`; real load numbers go in `ratelimit-results.md`.

## SDE-12 — README for interviewers
- **Type:** LOCAL. **Depends:** none (do last, once other IDs have real numbers). **Gap:** 12. **Files:** new `docs/10-production-plan/interviewer-readme.md` (or `README.interview.md` at repo root).
- **Target:** architecture diagram, sequence diagram of one write action (human-in-the-loop confirm + idempotency key), trade-offs section, "how to run it" section.
- **Tests:** none (doc). **Verify:** `verify.sh SDE-12` checks the file exists and has a "Sequence" and a "Trade-offs" heading.

## SDE-13 — DSA explanations
- **Type:** LOCAL. **Depends:** none. **Gap:** 13. **Files:** new `docs/10-production-plan/dsa-explanations.md`.
- **Target:** one clean, whiteboard-ready explanation each for: RRF merge complexity, the BM25 inverted index (pairs with P23-D1), Luhn/Verhoeff checksum validation for PII, and the LangGraph bounded loop.
- **Tests:** none (doc). **Verify:** `verify.sh SDE-13` checks the file exists and names all four topics.

---

## What this phase does not do
It does not decide what number goes on the resume. `source/projects/sahay.md` is only updated by a human,
after the matching work order above has real evidence, per the rule in `sde-gaps-source.md`.
