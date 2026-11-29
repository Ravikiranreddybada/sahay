# Phase 2 — Operable (weeks 5-10)

Goal: you can see, page, drain, and survive load. Fields and rules: see [phase-0-deployable.md](phase-0-deployable.md) and [agent-protocol.md](agent-protocol.md).
Test names start `test_<id>_`. Use the `Find` grep, not line numbers.

Suggested order: SE-2, SE-5, SE-6, SE-7, R-8, R-9, R-10, R-13, SE-3, SE-4, D-4, D-8, D-9, D-10, D-11, S-5, S-6, S-10, S-11, S-12, I-2, I-3, R-11, I-4, I-5, I-6.

---

## SE-2 — Structured logging and correlation IDs
- **Type:** LOCAL. **Depends:** none. **Audit:** SE-2. **Files:** `backend/sahay/main.py` (middleware), `backend/sahay/obs/` (new `logging.py`), `backend/sahay/mcp_servers/hub.py` (propagate header), `backend/pyproject.toml` (add `structlog` pinned), test `backend/tests/test_logging.py`.
- **Find:** `grep -rn 'logging\.\|getLogger' backend/sahay | head -30`
- **Target:** JSON logs with `request_id`, `thread_id`, `trace_id`, `user_hash` (never raw id, never message body, never phone). `traceparent` header sent hub -> MCP and read there. Exception logs carry class and a redacted message.
- **Tests:** `test_se2_log_line_is_json_with_ids`, `test_se2_no_message_body_in_logs`, `test_se2_traceparent_reaches_mcp_server`, `test_se2_exception_text_is_redacted`.
- **Verify:** `verify.sh SE-2`.

## SE-5 — Lint, types, lockfile, supply chain in CI
- **Type:** MIXED. **Depends:** none. **Audit:** SE-5. **Files:** `backend/pyproject.toml` (ruff, mypy, import-linter config), `.github/workflows/ci.yml`, new lock file (`backend/requirements.lock` via `pip-compile` or `uv pip compile`), `backend/Dockerfile` (install from lock).
- **Target:** ruff (lint+format check) and mypy (start with `--ignore-missing-imports`, per-module strict where already clean) run in CI and are green. Lock file with hashes. `pip-audit` runs against the prod image or the lock. Actions pinned by commit SHA. `permissions: contents: read` default in each workflow.
- **Rule for agent:** ruff and mypy may not be installed here. Install into `.venv` with `pip install ruff mypy` if the user allows it; otherwise report "not run". Never fix lint by adding blanket ignores.
- **Verify:** `verify.sh SE-5` greps: workflow contains `ruff` and `mypy`; `permissions:` present; lock file exists; no `uses: .*@v[0-9]` tag-only pins left. LOCAL run of ruff/mypy pasted in report if installed.

## SE-6 — Migration runner: advisory lock, own module, checksums
- **Type:** LOCAL (+ real Postgres if available). **Depends:** none. **Audit:** SE-6, P2/P3 data (checksum, numbering). **Files:** `backend/sahay/channels/outbox.py` (grep `schema_migrations`), new `backend/sahay/store/migrate.py`, `backend/sahay/channels/migrate_outbox.py`, `backend/migrations/`, test `backend/tests/test_migrate.py`.
- **Target:** runner moved to `store/migrate.py`; takes `pg_advisory_lock`; records a checksum per file and refuses to run if an applied file changed; handles `CONCURRENTLY` statements outside a transaction; gap in numbering documented (004-009 reserved). Old import path keeps working (re-export).
- **Tests:** `test_se6_two_runners_do_not_double_apply` (Postgres; skip with reason + in-process fake of the lock), `test_se6_changed_applied_file_is_rejected`, `test_se6_concurrently_statement_runs_outside_transaction`, `test_se6_idempotent_rerun`.
- **Verify:** `verify.sh SE-6`.

## SE-7 — `chat_confirm` uses private agent internals
- **Type:** LOCAL. **Depends:** none. **Audit:** SE-7. **Files:** `backend/sahay/main.py`, `backend/sahay/agent/graph.py`, test `backend/tests/test_confirm_api.py`.
- **Find:** `grep -n '_pending' backend/sahay/main.py backend/sahay/agent/graph.py`
- **Target:** `agent.has_pending(user_id, thread_id)` public method; one shared FastAPI dependency for the pending check used by both routes; no `agent._pending` access in `main.py`; the `sub:thread_id` key is built in one place.
- **Tests:** `test_se7_confirm_without_pending_returns_409`, `test_se7_confirm_wrong_user_cannot_see_thread`, `test_se7_main_does_not_touch_private_pending` (greps source).
- **Verify:** `verify.sh SE-7` (also greps `_pending` absent in `main.py`).

## R-8 — Timeout hierarchy and propagated deadline
- **Type:** LOCAL. **Depends:** P0-C. **Audit:** R-8. **Files:** `backend/sahay/agent/graph.py`, `backend/sahay/agent/state.py`, `backend/sahay/llm/router.py`, `backend/sahay/mcp_servers/hub.py`, `backend/sahay/config.py`, `infra/terraform/services.tf` (ALB/target timeouts), test `backend/tests/test_deadline.py`.
- **Target:** edge 60 s -> turn 45 s -> LLM 20 s per attempt -> tool 5 s. A `deadline` in the turn state. Before any step, if remaining time < minimum for that step, skip to a graceful partial or the offline answer. No retry starts that cannot finish. Worst case per LLM call becomes bounded by the remaining deadline (today about 2 minutes).
- **Tests:** `test_r8_turn_never_exceeds_deadline`, `test_r8_retry_not_started_when_deadline_too_close`, `test_r8_emergency_answer_ignores_deadline_shedding`, `test_r8_tool_timeout_bounded_by_deadline`.
- **Verify:** `verify.sh R-8`.

## R-9 — Retry budget, bulkheads, load shedding
- **Type:** LOCAL. **Depends:** R-8. **Audit:** R-9. **Files:** `backend/sahay/llm/router.py`, `backend/sahay/mcp_servers/hub.py`, `backend/sahay/reliability/` (new `bulkhead.py`, `shed.py`), `backend/sahay/agent/graph.py`, test `backend/tests/test_bulkheads.py`.
- **Target:** global retry budget (retries <= X% of requests over a window). Per-dependency `asyncio.Semaphore` (LLM, each MCP server, DB). Hub handles every transport error type, not only `TimeoutError`, and has a per-server breaker. Load shedding by priority: shed smalltalk first, then low-risk FAQ; **never shed emergency triage or confirmed writes**.
- **Tests:** `test_r9_retry_budget_blocks_retry_storm`, `test_r9_semaphore_caps_concurrency`, `test_r9_connection_error_trips_server_breaker`, `test_r9_smalltalk_shed_before_faq`, `test_r9_emergency_never_shed`.
- **Verify:** `verify.sh R-9`.

## R-10 — Degradation controller
- **Type:** LOCAL. **Depends:** R-9. **Audit:** R-10. **Files:** new `backend/sahay/reliability/degradation.py`, `backend/sahay/main.py`, `backend/sahay/llm/router.py`, docs `docs/04-system-design/reliability-and-degradation.md`, test `backend/tests/test_degradation.py`.
- **Target:** a controller moves a global level L0-L4 from breaker state, latency and error rate. Level is published in Redis (all replicas agree) with hysteresis (no flapping). Level shows in `/v1/meta` (ops) and in a metric. Fault-injection tests move through all levels.
- **Tests:** `test_r10_levels_escalate_on_failures`, `test_r10_hysteresis_prevents_flapping`, `test_r10_level_shared_across_two_instances`, `test_r10_l4_serves_offline_engine_and_emergency_still_works`.
- **Verify:** `verify.sh R-10`. Eval gate green.

## R-13 — One uvicorn worker per task
- **Type:** MIXED. **Depends:** R-12. **Audit:** R-13. **Files:** `backend/Dockerfile` (`ENV PORT=8000 WEB_CONCURRENCY=2`), `infra/terraform/services.tf` (API task `environment`), `docker-compose.yml`.
- **Find:** `grep -rn 'WEB_CONCURRENCY' backend/Dockerfile infra docker-compose.yml render.yaml`
- **Now:** `WEB_CONCURRENCY=2` on a 2 GB task doubles per-process state (index, cache fallback, breakers, local buckets), halves memory headroom, doubles the fail-open multiplication.
- **Target:** Dockerfile default `WEB_CONCURRENCY=1`. Terraform sets `WEB_CONCURRENCY` = "1" explicitly on the API task. Scale by task count (autoscaling), not workers. Note the memory math in `docs/04-system-design/scaling-strategy.md`. `render.yaml` already sets 1: leave it.
- **Tests (new):** `test_r13_dockerfile_default_is_one_worker`, `test_r13_terraform_sets_one_worker` (both read the files and assert).
- **Verify:** `verify.sh R-13` (static greps; no runtime claim).
- **Not in scope:** autoscaling metric (P0-B3/I-2).

## SE-3 — SSE heartbeat, event ids, resume
- **Type:** LOCAL. **Depends:** none. **Audit:** SE-3. **Files:** `backend/sahay/main.py` (stream route), `web/app/` (stream client; read `web/AGENTS.md` first), test `backend/tests/test_sse.py`.
- **Target:** `: ping` comment every 15 s while a turn runs; each event has an `id:`; `Last-Event-ID` resumes by replaying events not yet seen from a short-lived buffer (Redis list or in-memory with TTL); a client reconnect during a turn does not start a second turn.
- **Tests:** `test_se3_heartbeat_sent_during_idle`, `test_se3_events_have_ids`, `test_se3_resume_replays_missed_events`, `test_se3_reconnect_does_not_start_second_turn`.
- **Verify:** `verify.sh SE-3`. Web: `cd web && npm run build` green.

## SE-4 — Graceful shutdown
- **Type:** MIXED. **Depends:** SE-3. **Audit:** SE-4. **Files:** `backend/sahay/main.py` (lifespan), `backend/Dockerfile` (uvicorn `--timeout-graceful-shutdown`), `infra/terraform/services.tf` (`stopTimeout`, `initProcessEnabled`), test `backend/tests/test_shutdown.py`.
- **Target:** on SIGTERM: stop accepting new turns (readyz fails), drain in-flight turns up to a deadline, then close pools. `stopTimeout` > drain deadline. Workers (`run_worker`) release leases on shutdown.
- **Tests:** `test_se4_inflight_turn_finishes_after_sigterm`, `test_se4_new_turn_rejected_while_draining`, `test_se4_worker_releases_lease_on_shutdown`.
- **Verify:** `verify.sh SE-4`. Terraform greps `stopTimeout`.

## D-4 — Semantic cache is O(n) and blocks the loop
- **Type:** LOCAL. **Depends:** D-1, D-3. **Audit:** D-4. **Files:** `backend/sahay/reliability/redis_backends.py` (cache `get`), `backend/sahay/reliability/cache.py`, test `backend/tests/test_cache_perf.py`.
- **Target:** lookups do not `hgetall` the whole namespace. Use a vector index (Redis Stack, or pgvector once Phase 3 lands) or a bounded candidate set by exact-key prefilter. Embedding and JSON parsing run in an executor, not inside `async def` on the loop. Single-flight lock per key so a stampede triggers one generation.
- **Tests:** `test_d4_lookup_cost_does_not_grow_with_entries` (time/ops count with 100 vs 5000 entries within a factor), `test_d4_embedding_runs_off_event_loop`, `test_d4_stampede_generates_once`.
- **Verify:** `verify.sh D-4`.

## D-8 — Index build race and per-replica `kb_version`
- **Type:** LOCAL. **Depends:** none. **Audit:** D-8. **Files:** `backend/sahay/rag/index.py` (grep `_build_lock`, `build`), test `backend/tests/test_index_build.py`.
- **Target:** whole `build()` runs under the lock; the new index is built off to the side and swapped as one immutable snapshot; `kb_version` is derived from content hash so two replicas with the same KB agree; (publishing a shared artifact is Phase 3).
- **Tests:** `test_d8_concurrent_reloads_do_not_corrupt_vectors`, `test_d8_kb_version_same_across_instances`, `test_d8_reads_never_see_partial_index`.
- **Verify:** `verify.sh D-8`.

## D-9 — Trace write is sync under a global lock; list has no pagination
- **Type:** LOCAL. **Depends:** P0-D2. **Audit:** D-9. **Files:** `backend/sahay/obs/tracing.py`, `backend/sahay/main.py` (traces routes), new migration `015_trace_indexes.sql`, test `backend/tests/test_trace_store.py`.
- **Target:** trace writes go to a bounded async queue and a batch writer (drop-oldest with a metric if full; never block a turn). `list` uses keyset pagination (`before` cursor), supports `user_id` filter; index on `(user_id, thread_id)`.
- **Tests:** `test_d9_turn_not_blocked_by_slow_trace_store`, `test_d9_queue_full_drops_and_counts`, `test_d9_keyset_pagination_stable`, `test_d9_filter_by_user`.
- **Verify:** `verify.sh D-9`.

## D-10 — Redis hardening in code (and AUTH/KMS in Terraform)
- **Type:** MIXED. **Depends:** none. **Audit:** D-10. **Files:** `backend/sahay/factory.py` (grep `from_url`), `backend/sahay/config.py`, `infra/terraform/data.tf`, test `backend/tests/test_redis_config.py`.
- **Target:** client created with `max_connections`, `health_check_interval`, `retry_on_timeout`, socket timeouts, TLS and AUTH from settings. Key prefixes separate rate-limit/admission from cache. Terraform: `maxmemory-policy volatile-lru`, AUTH token, encryption at rest and in transit, snapshots. Separate instance or at least separate prefix documented.
- **Tests:** `test_d10_client_options_applied`, `test_d10_prod_requires_tls_or_auth_setting`, `test_d10_key_prefixes_distinct`.
- **Verify:** `verify.sh D-10`: tests PASS, Terraform greps `STATIC-OK`.

## D-11 — S3 trace bucket and SQS queues have no code behind them
- **Type:** HUMAN decision then LOCAL/INFRA. **Depends:** D-7. **Audit:** D-11. **Files:** `infra/terraform/data.tf`, `infra/terraform/main.tf` (IAM grants), `infra/terraform/services.tf` (queue alarm), `backend/sahay/obs/tracing.py`.
- **Decision (H-4):** build the cold trace path (parquet to S3) or remove unused S3/SQS resources. While open, build only the decision-neutral exporter interface and lifecycle documentation; do not activate either path. H-4 gates production acceptance, not engineering.
- **After H-4, if "remove":** delete the resources and IAM grants; static check: no `aws_s3_bucket.traces` / `aws_sqs_queue` references remain. If "build": exporter with `boto3` pinned, unit-tested with a stub client, bounded retries.
- **Verify:** `verify.sh D-11` reports `MANUAL` while H-4 is open; after the decision it verifies the selected local/static implementation.

## S-5 — Auth lifecycle
- **Type:** MIXED. **Depends:** none. **Audit:** S-5, P2/P3 security (JWKS discovery, audience). **Files:** `backend/sahay/auth.py` (`verify_oidc`), `backend/sahay/main.py`, `web/app/api/` (logout route; read `web/AGENTS.md`), `web/lib/` (`oidc.ts`), test `backend/tests/test_auth_lifecycle.py`.
- **Target:** (1) Redis `jti` denylist checked in `verify_oidc`, TTL = token remaining life. (2) Logout calls the IdP `end_session_endpoint` (RP-initiated) and adds the `jti` to the denylist. (3) Short access tokens plus refresh flow. (4) Backend uses OIDC discovery (not a hard-coded JWKS path); `get_trace` verification is not run synchronously on the loop. (5) API requires its own audience; the web ID token cannot satisfy the API (no fallback to `OIDC_CLIENT_ID`). (6) Checkpoint key `sub:thread_id` cannot collide if `sub` contains `:` (encode).
- **Tests:** `test_s5_revoked_jti_rejected`, `test_s5_logout_revokes_current_token`, `test_s5_id_token_not_accepted_as_api_token`, `test_s5_discovery_used_for_jwks`, `test_s5_sub_with_colon_does_not_collide`.
- **Verify:** `verify.sh S-5`. IdP end-session behavior needs a real IdP (RC-7, HUMAN/INFRA).

## S-6 — PII leaks around the redactor
- **Type:** LOCAL. **Depends:** none. **Audit:** S-6. **Files:** `backend/sahay/channels/outbox.py` (payload), `backend/sahay/store/handoff.py` (`packet.error`), `backend/sahay/safety/` (redactor), `backend/pyproject.toml` (NER dependency if chosen; pin), test `backend/tests/test_pii_leaks.py`.
- **Target:** redact `str(exc)` before it enters a handoff packet; outbox stores recipient as a token with a lookup the sender resolves at send time (or encrypts the payload with an app key from Secrets Manager); extend the redactor beyond regex to names, addresses, DOB, MRN (Presidio-style, multilingual) behind an interface so the offline path keeps working without the model download.
- **Tests:** `test_s6_handoff_error_text_is_redacted`, `test_s6_outbox_payload_has_no_plain_phone`, `test_s6_redactor_catches_name_address_dob_mrn_fixtures`, `test_s6_redactor_offline_fallback_works_without_model`.
- **Verify:** `verify.sh S-6`. The redaction eval set (add a small fixture file) must show recall; a human reviews the fixtures.

## S-10 — Per-user token and cost budgets (OWASP LLM04)
- **Type:** LOCAL. **Depends:** R-2. **Audit:** S-10. **Files:** `backend/sahay/reliability/` (new `budget.py`), `backend/sahay/llm/router.py` (usage accounting), `backend/sahay/config.py`, `backend/sahay/obs/metrics.py`, test `backend/tests/test_budgets.py`.
- **Target:** daily per-user token and cost budget in Redis; a turn that would exceed it gets a polite refusal (emergency triage is exempt); alert metric when a user reaches 80%.
- **Tests:** `test_s10_user_blocked_after_budget`, `test_s10_emergency_exempt_from_budget`, `test_s10_budget_resets_next_day`, `test_s10_two_users_independent`.
- **Verify:** `verify.sh S-10`.

## S-11 — Request-size middleware reads the whole body first
- **Type:** LOCAL (+ INFRA for WAF). **Depends:** none. **Audit:** S-11, I-6. **Files:** `backend/sahay/main.py` (grep `max_body` or size middleware), `web/app/api/[...path]/route.ts`, test `backend/tests/test_body_limit.py`.
- **Target:** enforce limit with `Content-Length` check and a streaming byte counter at the ASGI layer; reject early with 413; also set at ALB/WAF (I-6).
- **Tests:** `test_s11_oversize_content_length_rejected_without_reading`, `test_s11_chunked_body_over_limit_rejected`, `test_s11_normal_body_passes`.
- **Verify:** `verify.sh S-11`.

## S-12 — Security groups, IAM, hub-to-MCP transport
- **Type:** INFRA (code + static). **Depends:** P0-B. **Audit:** S-12. **Files:** `infra/terraform/services.tf`, `infra/terraform/main.tf`, `backend/sahay/mcp_servers/hub.py`, `backend/sahay/config.py`.
- **Target:** `data` SG two exact rules (5432, 6379); per-service task and exec roles (MCP gets only DB secret, not all secrets/SQS/S3); per-service bearer tokens with rotation; TLS or Service Connect mTLS between hub and MCP.
- **Verify:** `verify.sh S-12` -> `STATIC-OK` if greps pass (no `from_port = 5432` with `to_port = 6379` range, at least 2 distinct task roles). Human `terraform plan` (RC-1).

## I-2 — Metrics and trace path
- **Type:** MIXED. **Depends:** P0-B3, SE-2. **Audit:** I-2. **Files:** `backend/sahay/main.py` (`/metrics`), `backend/sahay/obs/otel.py`, `infra/terraform/services.tf` (collector sidecar, metrics port), `backend/sahay/obs/metrics.py` (emit `InFlightTurnsPerTask` via EMF), test `backend/tests/test_metrics_path.py`.
- **Target:** `/metrics` on a separate internal-only port (or scoped service credential) so Prometheus can scrape without ops MFA; an OTLP collector (ADOT, Tempo or Langfuse) deployed; `SAHAY_OTLP_ENDPOINT` set in the task definition; the in-flight metric emitted so the custom autoscaling policy can come back.
- **Tests:** `test_i2_metrics_port_not_publicly_routed` (config check), `test_i2_metrics_endpoint_has_expected_series`, `test_i2_inflight_metric_emitted_as_emf_line`.
- **Verify:** `verify.sh I-2`: tests PASS, Terraform `STATIC-OK`.

## I-3 — Observability as code
- **Type:** INFRA. **Depends:** I-2. **Audit:** I-3. **Files:** new `infra/observability/` (dashboards JSON, alert rules), `infra/terraform/` alarms with SNS, `docs/04-system-design/observability-and-slos.md`.
- **Target:** dashboards as code; SLO alerts to paging; per-language synthetic canaries including one emergency phrase; each alarm links its runbook (`docs/07-debugging/failure-mode-playbook.md#...`).
- **Verify:** `verify.sh I-3` -> `STATIC-OK` if files exist and every alarm has `alarm_actions`. Human proves paging works (RC-8).

## R-11 — SLOs computed, burn-rate alerts
- **Type:** INFRA. **Depends:** I-2, I-3. **Audit:** R-11. **Files:** `infra/observability/`, `docs/04-system-design/observability-and-slos.md`.
- **Target:** recording rules for availability and latency SLIs; burn-rate alerts (1 h/5 m and 6 h/30 m); alarm count grows beyond the existing 2.
- **Verify:** `verify.sh R-11` -> `STATIC-OK` if rules files parse (YAML) and contain both windows.

## I-4 — Container and task hardening
- **Type:** MIXED. **Depends:** none. **Audit:** I-4. **Files:** `backend/Dockerfile`, `web/Dockerfile`, new `backend/.dockerignore`, new `web/.dockerignore`, `infra/terraform/services.tf`.
- **Target:** multi-stage builds; base images pinned by digest; `.dockerignore` excludes `.env*`, `.git`, `node_modules`, `evals/` (prod image), tests; ECS tasks get `stopTimeout`, `readonlyRootFilesystem` (with tmpfs where needed), `initProcessEnabled`; MCP services get a deployment circuit breaker and autoscaling.
- **Verify:** `verify.sh I-4` greps each item. Docker build is a human/CI check if Docker is absent.

## I-5 — Data store hardening in Terraform
- **Type:** INFRA. **Depends:** I-1e. **Audit:** I-5. **Files:** `infra/terraform/data.tf`.
- **Target:** Aurora with CMK, Performance Insights, log exports, reader autoscaling; Redis AUTH, KMS, snapshots; S3 versioning and a TLS-only bucket policy.
- **Verify:** `verify.sh I-5` -> `STATIC-OK` via greps.

## I-6 — WAF body-size rule and CSP vs real traffic
- **Type:** INFRA (needs a browser and real payloads; also the user's rule: ask before browser testing). **Depends:** P0-B. **Audit:** I-6.
- **Target:** test big chat/history POSTs through the WAF CommonRuleSet `SizeRestrictions_BODY` rule; add a scoped exclusion if it blocks legit traffic. Test CSP `script-src 'self'` with Next.js hydration; add nonce support if it breaks.
- **Rule:** an agent may prepare the test plan and Terraform exclusion. It may not claim either was verified. Ask the user before any Playwright/Chrome use.
- **Verify:** `verify.sh I-6` -> `MANUAL`. Evidence in tracker (RC-5).

## Security and reliability additions (added 2026-11-27, research addition — not from audit-v2)
Source: ECC agent research (architect, mle-reviewer gap audit). Done for the interview-proof-point goal (Phase 5).

## S-13 — Guardrail classifier before the LLM call
- **Type:** LOCAL. **Depends:** none. **Files:** new `backend/sahay/safety/guardrail.py`, test `backend/tests/test_guardrail.py`.
- **Target:** M-6/M-11 cover jailbreak prompts in eval, but nothing screens a live request before it reaches the LLM. Add a classifier pass (candidate: Llama Guard 3, open weight) for prompt-injection/jailbreak/toxicity; a hit routes to the existing deterministic refusal path, never to the LLM. Emergency triage path is unaffected (it is already deterministic, no LLM).
- **Tests:** `test_s13_flagged_input_never_reaches_llm`, `test_s13_emergency_path_bypasses_guardrail_latency`, `test_s13_guardrail_down_fails_open_or_closed_per_config`.
- **Verify:** `verify.sh S-13`.

## S-14 — Minimize PHI before the LLM call; cross-border transfer check
- **Type:** MIXED. **Depends:** H-9. **Files:** `backend/sahay/safety/` (redactor hook before the outbound LLM call, distinct from S-6's stored-copy redaction), test `backend/tests/test_phi_minimization.py`.
- **Target:** storage is `ap-south-1`, but the live user query goes to a US-based LLM vendor on every turn — no DPDP cross-border decision exists yet (H-9). Once H-9 is answered: strip/tokenize direct identifiers from the prompt before it leaves the process where the DPDP mechanism (SCC, consent) requires it.
- **Tests:** `test_s14_prompt_sent_to_llm_has_no_raw_phone_or_name` (fixture-based), `test_s14_minimization_disabled_until_h9_answered`.
- **Verify:** `verify.sh S-14` checks the disabled-by-default local implementation and reports `PASS-LOCAL`; H-9 still gates production activation.

## S-15 — Erasure must reach backups and snapshots, not just live rows
- **Type:** MIXED. **Depends:** S-2, H-3. **Files:** `backend/sahay/store/handoff.py` (grep erasure registry from S-2), `infra/terraform/data.tf` (backup retention), new doc `docs/10-production-plan/erasure-backup-gap.md`.
- **Target:** S-2 deletes from live stores only. Aurora `backup_retention_period` (currently 7 days per `data.tf`), automated snapshots, and the S3 trace archive (if H-4 keeps it) still hold erased data until retention expires. Document the real erasure latency (up to the backup window) in the DPDP erasure response; this is a disclosure fix, not a guarantee that backups are purged immediately (restoring and re-deleting from every snapshot is not realistic).
- **Tests:** `test_s15_erasure_response_states_backup_retention_window`.
- **Verify:** `verify.sh S-15`.

## R-14 — Dedicated latency SLO and alarm for the emergency path
- **Type:** INFRA. **Depends:** R-11, I-3. **Files:** `infra/observability/` (new alarm), `docs/04-system-design/observability-and-slos.md`.
- **Target:** R-8/R-9/R-10 already protect the emergency path mechanically (deterministic, never shed, ignores deadline shedding), but R-11's SLOs are generic. Add a dedicated p99 latency budget and alarm specifically for detect-to-response on the emergency intent, separate from the general turn SLO.
- **Verify:** `verify.sh R-14` -> `STATIC-OK` if the alarm rule exists and is scoped to the emergency intent metric.

## Phase 2 exit
LOCAL items PASS; INFRA items `STATIC-OK` with human staging evidence; paging test done (RC-8); load test run at 2x expected peak (RC-9).
