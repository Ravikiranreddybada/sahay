# Phase 1 — Safe to launch (weeks 1-4)

Goal: no known double-write, data-loss, wrong-clinical-answer, or privacy hole on the launch path.
Read [agent-protocol.md](agent-protocol.md) first. Fields are explained at the top of [phase-0-deployable.md](phase-0-deployable.md).
Line numbers drift: use the `Find` grep. Test names must start `test_<id>_` (lower case, no dash).

Suggested order: P0-C, P0-D, R-7, R-1, R-2, R-3, R-4, R-5, R-6, D-1, D-2, D-3, M-3, M-4, S-8, S-7, S-9, D-5, D-6, D-7, S-2, S-3, S-4, P0-F, P0-E.

---

## P0-C — Redis turn lock expires mid-turn
- **Type:** LOCAL. **Depends:** none. **Audit:** section 2 P0-C.
- **Files:** `backend/sahay/agent/graph.py` (grep `redis.lock`, `blocking_timeout`, `slot`), `backend/sahay/reliability/redis_backends.py`, `backend/sahay/reliability/admission.py`, new test `backend/tests/test_turn_lock.py`.
- **Find:** `grep -n 'redis.lock\|blocking_timeout\|LockError\|LockNotOwned\|admission' backend/sahay/agent/graph.py`
- **Now:** `lock(timeout=30, blocking_timeout=5)` is never renewed. Turns can take longer. A second turn enters the same thread. Release raises `LockNotOwnedError`. `LockError` on acquire is uncaught. Admission slot is taken before the lock, so a waiting turn holds a slot.
- **Target:**
  1. The lock renews itself while the turn runs (background renew task, cancelled in `finally`), or uses a token-checked lease with periodic extend.
  2. Failure to acquire within `blocking_timeout` returns a normal "busy, try again" answer with status `busy` (never a broken stream, never a 500).
  3. `LockNotOwnedError` on release is caught and counted in a metric. It does not fail the turn.
  4. Lock is taken BEFORE the admission slot.
- **Tests (new):** use real `fakeredis` with Lua. `test_p0c_lock_renews_during_long_turn` (turn longer than lock timeout, second turn on same thread must still be blocked), `test_p0c_busy_returns_busy_answer`, `test_p0c_release_after_expiry_does_not_raise`, `test_p0c_lock_taken_before_admission_slot`.
- **Verify:** `verify.sh P0-C`. Run the new tests 5 times in a row; they must not be flaky (`pytest -k test_p0c_ --count`-style loop: `for i in 1 2 3 4 5; do ../.venv/bin/pytest -q -k test_p0c_ || break; done`).
- **Not in scope:** deadline propagation (R-8).

## P0-D — Persistence: pooled, async-safe, reconnecting
- **Type:** LOCAL (in-process + real Postgres when `SAHAY_TEST_DATABASE_URL` set). **Depends:** none. **Audit:** section 2 P0-D. **Big. Split into coordinated sub-orders; respect their dependencies.**
- **Files:** `backend/sahay/obs/tracing.py`, `backend/sahay/store/handoff.py`, `backend/sahay/channels/inbound_jobs.py`, `backend/sahay/channels/outbox.py`, `backend/sahay/mcp_servers/store.py`, `backend/sahay/main.py` (lifespan, `/readyz`), new `backend/sahay/store/pool.py`, `backend/pyproject.toml` only if a dependency pin is needed (`psycopg-pool` is already declared).
- **Find:** `grep -rn 'psycopg.connect\|threading.Lock\|psycopg_pool' backend/sahay`
- **Now:** five stores each hold ONE `psycopg.connect` behind a `threading.Lock`. Blocking calls run inside async handlers. After an exception the connection stays in an aborted transaction. After an Aurora failover every call fails until restart. `psycopg_pool` is never imported.
- **Sub-orders:**
  - **P0-D1 Pool module.** `store/pool.py`: one `AsyncConnectionPool` per process, `check=AsyncConnectionPool.check_connection`, `min_size`/`max_size` from settings (default derived from a new setting; document the math `max_connections / replicas`), `open()`/`close()` in lifespan. Tests: `test_p0d1_pool_reconnects_after_connection_killed`, `test_p0d1_pool_rolls_back_on_exception`, `test_p0d1_sizes_come_from_settings`.
  - **P0-D2 Traces store** on the pool, all methods `async`, callers updated. Test: `test_p0d2_trace_write_does_not_block_event_loop` (run a slow query fake; a concurrent coroutine must still tick).
  - **P0-D3 Handoff store.** Same. `test_p0d3_...`.
  - **P0-D4 Inbound jobs store.** Same. `test_p0d4_...`.
  - **P0-D5 Outbox store + worker.** Same. `test_p0d5_...`. Keep `FOR UPDATE SKIP LOCKED`, lease, backoff behavior unchanged (existing tests must pass unmodified).
  - **P0-D6 Domain store (MCP)** `_PostgresConnection`. Same. `test_p0d6_...`.
  - **P0-D7 Remove thread locks and `/readyz` per-probe connections.** `/readyz` uses the pool. Test: `test_p0d7_readyz_uses_pool_not_new_connection`.
- **Verify:** `verify.sh P0-D` greps that `psycopg.connect(` no longer appears in `backend/sahay/{obs,store,mcp_servers,channels}` except in migration CLI helpers explicitly allowed by the work order, and that `threading.Lock` is gone from those stores. All new tests pass. Existing storage tests pass unchanged.
- **Real Postgres proof (INFRA-lite):** if you have Docker: `docker compose up -d postgres`, set `SAHAY_TEST_DATABASE_URL`, run the suite, paste output. If not, say "not run against real Postgres".
- **Not in scope:** RDS Proxy (Terraform, I-1g), retention (D-7), indexes (D-5).

## R-7 — Failure path can itself fail
- **Type:** LOCAL. **Depends:** P0-D3 (handoff store async). **Audit:** section 3 R-7.
- **Files:** `backend/sahay/agent/graph.py` (`_failed_turn`), new test `backend/tests/test_failed_turn.py`.
- **Find:** `grep -n '_failed_turn\|handoffs.create' backend/sahay/agent/graph.py`
- **Now:** `_failed_turn` calls `handoffs.create` outside a try. If the DB caused the original failure, the "never a 500" handler throws.
- **Target:** wrap handoff creation in try/except. On failure: log error class (no message body), increment a metric, return a static safe message ("We could not finish this. Please try again or call support.") with status `failed` and `degraded=True`. Emergency text still gets the emergency static answer.
- **Tests:** `test_r7_handoff_db_down_still_returns_answer`, `test_r7_original_error_class_is_logged_not_message`.
- **Verify:** `verify.sh R-7`.

## R-1 — Admission counter TTL resets while turns run
- **Type:** LOCAL. **Depends:** none. **Audit:** section 3 R-1. **Files:** `backend/sahay/reliability/redis_backends.py` (class around `acquire`/`release`/`slot`), `backend/sahay/reliability/admission.py`, test `backend/tests/test_admission.py`.
- **Find:** `grep -n 'expire\|incr\|decr\|lease_s' backend/sahay/reliability/redis_backends.py`
- **Now:** TTL set only on first INCR, expires `lease_s` after creation regardless of in-flight turns. The cap can be exceeded up to 2x. DECR clamps at 0.
- **Target:** per-turn leases in a ZSET (member = turn id, score = expiry timestamp using Redis `TIME`). Count = `ZREMRANGEBYSCORE(-inf, now)` then `ZCARD`, in one Lua script (atomic). Release removes the member. A long turn renews its lease. Cap is never exceeded.
- **Tests (real fakeredis+Lua):** `test_r1_cap_never_exceeded_under_concurrency` (limit 5, 50 concurrent acquires, never more than 5 held), `test_r1_lease_expiry_frees_crashed_turn`, `test_r1_counter_survives_longer_than_lease_when_renewed`, `test_r1_release_unknown_turn_is_noop`.
- **Verify:** `verify.sh R-1`.

## R-2 — Rate limiter fails open to per-replica bucket; client clock; unbounded dict
- **Type:** LOCAL. **Depends:** none. **Audit:** section 3 R-2. **Files:** `backend/sahay/reliability/redis_backends.py` (limiter class), `backend/sahay/reliability/ratelimit.py`, test `backend/tests/test_ratelimit_failmode.py`.
- **Find:** `grep -n 'time.time\|except\|_b\b\|fallback' backend/sahay/reliability/ratelimit.py backend/sahay/reliability/redis_backends.py`
- **Now:** on Redis error the limiter falls to a per-replica local bucket, so effective limit is N times higher. Refill uses client `time.time()`. The `_b` dict never evicts.
- **Target:** (1) Redis failure on LLM-cost paths -> use `limit / N_expected_replicas` (new setting `expected_replicas`, default 2) local bucket, never the full limit. (2) Refill time from Redis `TIME` inside the Lua script. (3) Evict idle local buckets (LRU with max size or TTL sweep).
- **Tests:** `test_r2_redis_down_uses_divided_limit`, `test_r2_uses_redis_time_not_client_clock` (skew the client clock; result unchanged), `test_r2_local_buckets_are_evicted`.
- **Verify:** `verify.sh R-2`.

## R-3 — Circuit breaker can stick half-open forever
- **Type:** LOCAL. **Depends:** none. **Audit:** section 3 R-3. **Files:** `backend/sahay/reliability/breaker.py`, `backend/sahay/llm/router.py` (grep `except (LLMError, TimeoutError)`), test `backend/tests/test_breaker_probe.py`.
- **Find:** `grep -n '_half_open_probe' backend/sahay/reliability/breaker.py`; `grep -n 'except' backend/sahay/llm/router.py`
- **Now:** probe flag cleared only on success/failure. The router catches only `LLMError, TimeoutError`. A cancelled probe (client disconnect) blocks the model forever. Each retry attempt records a failure, so one request burns 3 of 5.
- **Target:** probe released in `finally` (including `CancelledError`). Any exception counts as a failure of that model (but `CancelledError` releases the probe without counting). Failures counted once per request, not per retry attempt. Add sliding-window failure rate and slow-call rate as options with defaults that keep current behavior.
- **Tests:** `test_r3_cancelled_probe_releases_half_open`, `test_r3_unexpected_exception_records_failure`, `test_r3_one_request_counts_one_failure`, `test_r3_existing_threshold_behavior_unchanged`.
- **Verify:** `verify.sh R-3`.

## R-4 — Outbox send has no timeout vs the lease
- **Type:** LOCAL. **Depends:** P0-D5. **Audit:** section 3 R-4. **Files:** `backend/sahay/channels/worker.py` (`dispatch_once`), `backend/sahay/channels/whatsapp.py` (sender), test `backend/tests/test_outbox_timeout.py`.
- **Find:** `grep -n 'lease_s\|sender\|wait_for' backend/sahay/channels/worker.py`
- **Now:** provider call has no timeout; a slow call outlives the 30 s lease; a second worker re-sends. Duplicate WhatsApp message.
- **Target:** `asyncio.wait_for(sender(...), 0.8 * lease_s)`. On timeout: mark attempt failed, schedule retry with backoff. Pass a provider idempotency key (outbox row id) in the request where the provider supports it; otherwise document at-least-once in `docs/04-system-design/reliability-and-degradation.md`.
- **Tests:** `test_r4_slow_provider_times_out_before_lease_expiry`, `test_r4_no_double_send_when_two_workers_race`, `test_r4_idempotency_key_sent`.
- **Verify:** `verify.sh R-4`.

## R-5 — Outbox retries forever, no dead state
- **Type:** LOCAL. **Depends:** P0-D5. **Audit:** section 3 R-5. **Files:** `backend/sahay/channels/outbox.py`, `backend/migrations/` (new `011_outbox_dead.sql` only if a column or status needs it), `backend/sahay/obs/metrics.py`, test `backend/tests/test_outbox_dead.py`.
- **Find:** `grep -n 'attempts\|backoff\|status' backend/sahay/channels/outbox.py`; compare with `grep -n 'dead' backend/sahay/channels/inbound_jobs.py`
- **Now:** backoff capped at 1 h, retries forever. Inbound jobs dead-letter at 5.
- **Target:** after `max_attempts` (setting, default 8) status becomes `dead`. A sweeper endpoint or function lists dead rows (ops only). Metric `outbox_dead_total`. Migration is idempotent.
- **Tests:** `test_r5_row_goes_dead_after_max_attempts`, `test_r5_dead_rows_not_dispatched`, `test_r5_dead_metric_increments`, `test_r5_migration_idempotent`.
- **Verify:** `verify.sh R-5`.

## R-6 — Lost inbound lease crashes worker and does not stop the turn
- **Type:** LOCAL. **Depends:** P0-D4. **Audit:** section 3 R-6. **Files:** `backend/sahay/channels/run_worker.py`, test `backend/tests/test_inbound_lease.py`.
- **Find:** `grep -n 'lost its lease\|CancelledError\|_renew_inbound' backend/sahay/channels/run_worker.py`
- **Now:** heartbeat raises `RuntimeError` on lost lease, only `CancelledError` is swallowed, so the process dies while the turn keeps running.
- **Target:** heartbeat sets a flag and cancels the running handler task. Outbound writes check the lease (fence) before sending. Worker logs and continues with the next job.
- **Tests:** `test_r6_lost_lease_cancels_handler_not_process`, `test_r6_outbound_write_is_fenced_after_lease_loss`.
- **Verify:** `verify.sh R-6`.

## D-1 — Cache namespace fills with expired entries and stops caching
- **Type:** LOCAL. **Depends:** none. **Audit:** section 3 D-1. **Files:** `backend/sahay/reliability/redis_backends.py` (cache class `get`/`put`), test `backend/tests/test_cache_capacity.py`.
- **Find:** `grep -n 'hlen\|hset\|expire\|max_entries' backend/sahay/reliability/redis_backends.py`
- **Now:** `put` extends the hash TTL on every write; entries carry their own `exp`; `hlen` counts expired ones; at 5000 `put` silently returns forever.
- **Target:** per-entry keys with `SET ... EX` plus a sorted set index for lookup, or trim expired entries inside `put`. Capacity is by live entries only.
- **Tests:** `test_d1_expired_entries_do_not_block_new_puts`, `test_d1_capacity_counts_live_entries_only`, `test_d1_ttl_respected`.
- **Verify:** `verify.sh D-1`.

## D-2 — Shared cache must never hold per-user answers
- **Type:** LOCAL. **Depends:** none. **Audit:** section 3 D-2. **Files:** `backend/sahay/reliability/cache.py` (`CACHEABLE_INTENTS`), `backend/sahay/reliability/redis_backends.py`, `backend/sahay/agent/graph.py` (the `not tool_results` check), test `backend/tests/test_cache_safety.py`.
- **Find:** `grep -rn 'CACHEABLE_INTENTS\|tool_results' backend/sahay`
- **Now:** safety rests on one allow-list plus a `not tool_results` check in the graph. It includes `claim_status`, `lab_booking`, `consult_booking`, which are tool-driven. A skipped or failed tool step could put one user's draft in the shared cache.
- **Target:** (1) `put` itself rejects any value that came from a turn with tool results or user-specific context (hard check at the cache layer, not only in the graph). (2) Reduce `CACHEABLE_INTENTS` to `policy_faq` and `refund_cancel` unless a human decides otherwise (record in report). (3) A unit test that fails if a per-user fixture reaches `put`.
- **Tests:** `test_d2_put_rejects_value_with_user_data`, `test_d2_tool_skipped_turn_not_cached`, `test_d2_cacheable_intents_exclude_tool_driven`, `test_d2_two_users_never_share_answer`.
- **Verify:** `verify.sh D-2`. Eval gate stays green.

## D-3 — Cache key lacks language, tenant, channel
- **Type:** LOCAL. **Depends:** D-2. **Audit:** section 3 D-3. **Files:** `backend/sahay/reliability/cache.py`, `backend/sahay/reliability/redis_backends.py` (`_key`), callers in `graph.py`, test `backend/tests/test_cache_key.py`.
- **Find:** `grep -n 'def _key' backend/sahay/reliability/*.py`
- **Target:** key includes `language`, `tenant` (default `default`), `channel` (`web`/`whatsapp`). WhatsApp answers (no citations) never served to web and the reverse.
- **Tests:** `test_d3_hinglish_does_not_hit_english_entry`, `test_d3_whatsapp_entry_not_served_to_web`, `test_d3_same_language_same_channel_hits`.
- **Verify:** `verify.sh D-3`.

## M-3 — No sampling parameters pinned
- **Type:** LOCAL. **Depends:** none. **Audit:** section 3 M-3. **Files:** `backend/sahay/llm/` (adapters, router, `base`/contract), `backend/sahay/config.py`, test `backend/tests/test_llm_sampling.py`.
- **Find:** `grep -rn 'temperature\|top_p\|max_tokens' backend/sahay/llm`
- **Now:** no `temperature` anywhere. Outputs not pinned; evals not reproducible.
- **Target:** explicit sampling per call kind (classify, plan, answer, repair) from settings: classify/plan/verify-repair `temperature=0`, answer a low value (document it). The adapters for Anthropic and Gemini pass them. Log the sampling in the trace span (no message text).
- **Tests (mock the provider HTTP client, capture the request):** `test_m3_classify_sends_temperature_zero`, `test_m3_answer_sends_configured_temperature`, `test_m3_gemini_adapter_sends_generation_config`.
- **Verify:** `verify.sh M-3`.

## M-4 — Prompt version is hand-typed
- **Type:** LOCAL. **Depends:** none. **Audit:** section 3 M-4. **Files:** `backend/sahay/agent/prompts/`, `backend/sahay/agent/graph.py` or wherever `prompt_version` is set, test `backend/tests/test_prompt_version.py`.
- **Find:** `grep -rn 'prompt_version\|"v4"' backend/sahay`; `ls backend/sahay/agent/prompts`
- **Target:** `prompt_version` = short hash (first 12 hex) of the SHA-256 of all prompt files, sorted by name. Changing one byte in a prompt changes the version and so the cache namespace.
- **Tests:** `test_m4_version_changes_when_prompt_changes` (use a temp copy), `test_m4_version_stable_across_runs`, `test_m4_version_in_cache_key`.
- **Verify:** `verify.sh M-4`.

## S-8 — WhatsApp verify token default and timing-safe compare
- **Type:** LOCAL. **Depends:** none. **Audit:** section 3 S-8. **Files:** `backend/sahay/config.py` (`whatsapp_verify_token`, `check_settings`), `backend/sahay/main.py` (grep `hub.verify_token`), test `backend/tests/test_whatsapp_verify.py`.
- **Find:** `grep -rn 'verify_token' backend/sahay`
- **Target:** `check_settings` rejects the default `sahay-dev-verify` (and empty) outside dev. Comparison uses `hmac.compare_digest`.
- **Tests:** `test_s8_default_verify_token_rejected_in_prod`, `test_s8_wrong_token_returns_403`, `test_s8_right_token_returns_challenge`.
- **Verify:** `verify.sh S-8` (also greps `compare_digest` in `main.py`).

## S-7 — Ambiguous family member match silently picks the first
- **Type:** LOCAL. **Depends:** none. **Audit:** section 3 S-7. **Files:** `backend/sahay/mcp_servers/servers.py` (`_member`), test `backend/tests/test_member_ambiguity.py`.
- **Find:** `grep -n 'def _member' backend/sahay/mcp_servers/servers.py`
- **Target:** if a term (for example "son") matches more than one consented member, raise `ToolError` listing the options (names/relations only, no health data) so the agent asks the user. Single match behavior unchanged. Consent rules unchanged (unexpired, unrevoked, scoped, fail-closed).
- **Tests:** `test_s7_two_sons_raises_with_options`, `test_s7_single_match_unchanged`, `test_s7_unconsented_member_never_listed_as_option`.
- **Verify:** `verify.sh S-7`.

## S-9 — No IP-based rate limit; proxy IP not trusted
- **Type:** MIXED. **Depends:** R-2. **Audit:** section 3 S-9. **Files:** `backend/sahay/main.py` (middleware, dev-login route), `backend/Dockerfile` / task command (uvicorn flags), `infra/terraform/services.tf` (WAF rate-based rule), test `backend/tests/test_ip_ratelimit.py`.
- **Find:** `grep -n 'client.host\|forwarded' backend/sahay/main.py`; `grep -n 'rate_based_statement' infra/terraform/services.tf`
- **Target:** (1) uvicorn runs with `--proxy-headers --forwarded-allow-ips` set from a setting (default: the VPC CIDR placeholder, documented). (2) Per-IP limit on unauthenticated routes (`dev-login`, webhooks verify, `/readyz` detail). (3) WAF `rate_based_statement` rule in Terraform.
- **Tests:** `test_s9_unauthenticated_route_limited_per_ip`, `test_s9_forwarded_for_used_only_from_trusted_proxy`, `test_s9_two_ips_have_separate_buckets`.
- **Verify:** `verify.sh S-9`: LOCAL tests PASS; WAF grep `STATIC-OK`.

## D-5 — Missing indexes
- **Type:** LOCAL (migration file + SQLite test) + INFRA (apply on Postgres). **Depends:** none. **Audit:** section 3 D-5. **Files:** new `backend/migrations/011_indexes.sql`, `backend/sahay/mcp_servers/store.py` (SQLite DDL if indexes should exist there too), test `backend/tests/test_indexes.py`.
- **Find:** `grep -n 'CREATE INDEX' -r backend/migrations backend/sahay`; list tables with `grep -n 'CREATE TABLE' backend/sahay/mcp_servers/store.py backend/migrations/*.sql`
- **Target:** an index on the per-user key (and per-user + date where the tool sorts by date) for: orders, lab_bookings, claims, surgeries, children, vaccine_doses, medications, lab_results, consents, members, appointments, reminder_log. Use `CREATE INDEX CONCURRENTLY IF NOT EXISTS` in the Postgres migration. NOTE: `CONCURRENTLY` cannot run in a transaction; the migration runner must handle that (see SE-6; if the runner wraps in a transaction, ask a human, write `BLOCKED:`).
- **Tests:** `test_d5_every_user_keyed_table_has_index` (read the schema, assert each table that has a user key column has an index starting with that column), `test_d5_migration_idempotent`.
- **Verify:** `verify.sh D-5`. Human: `EXPLAIN` on staging shows index scans (evidence in tracker).

## D-6 — Dates stored as TEXT, no FKs or CHECKs
- **Type:** LOCAL + INFRA. **Depends:** D-5, SE-6 (migration lock). **Audit:** section 3 D-6. **Files:** new `backend/migrations/012_typed_dates.sql`, `backend/sahay/mcp_servers/servers.py` (consent expiry compare near `_member`), `backend/sahay/mcp_servers/store.py`, test `backend/tests/test_typed_dates.py`.
- **Target:** Postgres columns become `DATE`/`TIMESTAMPTZ`; consent expiry compared as a real timestamp; FKs and CHECKs for status enums where safe. Migration is reversible by a documented down script in `docs/10-production-plan/` notes or a `012_..._down.sql` kept out of the auto-runner. SQLite keeps TEXT but the code compares parsed dates, not strings.
- **Tests:** `test_d6_consent_expiry_compares_dates_not_strings`, `test_d6_bad_date_rejected`, `test_d6_fk_blocks_orphan_rows` (Postgres, skip with reason if absent, plus in-process variant for the date compare).
- **Verify:** `verify.sh D-6`. A human must rehearse the migration on a copy of real data first (evidence in tracker).

## D-7 — No retention anywhere
- **Type:** MIXED (needs a human retention policy per table). **Depends:** P0-D. **Audit:** section 3 D-7. **Files:** new `backend/sahay/store/retention.py`, `backend/sahay/config.py` (retention days per table), new migration for trace partitioning if chosen, test `backend/tests/test_retention.py`, `docs/10-production-plan/human-decisions.md` (H-3).
- **Target:** a retention job that deletes or anonymises rows older than a setting for: traces, feedback, handoff packets, outbox, `inbound_seen`, idempotency, `reminder_log`. Defaults come from H-3 (human). Until H-3 is answered the defaults are the conservative ones written in the work order's report, and the job is OFF by default (`retention_enabled=False`).
- **Tests:** `test_d7_old_rows_deleted_new_rows_kept` per table, `test_d7_job_off_by_default`, `test_d7_batch_delete_is_bounded` (does not lock the table: deletes in batches).
- **Verify:** `verify.sh D-7`. Human sets real retention numbers (H-3).

## S-2 — Erasure is incomplete and can report success while data remains
- **Type:** LOCAL. **Depends:** P0-D. **Audit:** section 3 S-2. **Files:** `backend/sahay/main.py` (grep `adelete_thread`, `/v1/me`), `backend/sahay/obs/tracing.py` (`delete_user`), `backend/sahay/store/handoff.py`, `backend/sahay/channels/outbox.py`, `backend/sahay/channels/inbound_jobs.py`, `backend/sahay/mcp_servers/store.py`, new `backend/sahay/store/erasure.py`, test `backend/tests/test_erasure.py`.
- **Find:** `grep -n 'adelete_thread\|delete_user\|/v1/me' backend/sahay/main.py backend/sahay/obs/tracing.py`
- **Now:** deletes checkpoints, traces, feedback only. Handoffs (`packet.last_message`), outbox (body, phone), inbound dedup, idempotency results, reminder logs stay. Failed `adelete_thread` is swallowed. A thread whose trace was never saved is never found. No step-up auth. Export has matching gaps (feedback, handoffs, outbox, family-member records).
- **Target:**
  1. One erasure routine over a registry of every user-keyed table/store. Each store registers `erase(user_id)` and `export(user_id)`.
  2. Response lists per-store status (`erased`, `failed`, counts). A failure is returned, retried by a job, never swallowed.
  3. Threads are found from the checkpoint store itself, not only from traces.
  4. Export covers every registered store.
  5. Step-up: erasure needs a recent re-auth (`auth_time` within N minutes) or a second confirmation token.
  6. A test that FAILS when a new user-keyed table exists but is not registered (scan schema for `user_id`/`sub`/`phone` columns, compare with the registry).
- **Tests:** `test_s2_erase_removes_rows_from_every_store`, `test_s2_failed_store_is_reported_and_retried`, `test_s2_thread_without_trace_is_erased`, `test_s2_export_includes_every_store`, `test_s2_unregistered_user_table_fails_test`, `test_s2_requires_recent_auth`.
- **Verify:** `verify.sh S-2`.
- **Not in scope:** audit trail (S-3). Legal retention exceptions (H-3).

## S-3 — Erasure deletes the access trail
- **Type:** LOCAL (+ HUMAN review of fields). **Depends:** S-2, P0-D. **Audit:** section 3 S-3. **Files:** new migration `backend/migrations/013_access_audit.sql`, `backend/sahay/mcp_servers/servers.py` (`_member` and health tools), new `backend/sahay/store/access_audit.py`, test `backend/tests/test_access_audit.py`.
- **Target:** append-only `access_audit` table: actor user, subject member, scope, tool, timestamp, allowed/denied. No health values. Written on every family-record read and every consent denial. On erasure of the actor or subject, the row is pseudonymised (hash with a server-side pepper), not deleted. No UPDATE/DELETE path in code except the pseudonymise function.
- **Tests:** `test_s3_every_family_read_writes_audit_row`, `test_s3_denied_read_is_logged`, `test_s3_erasure_pseudonymises_not_deletes`, `test_s3_no_health_values_in_audit_row`, `test_s3_table_has_no_update_or_delete_in_code`.
- **Verify:** `verify.sh S-3`.

## S-4 — Consent has no provenance
- **Type:** HUMAN (legal) then LOCAL. **Depends:** S-3, H-1 (human-decisions). **Audit:** section 3 S-4. **Do not start code until a human answers H-1.**
- **Files (after H-1):** `backend/sahay/main.py` (new routes), `backend/sahay/mcp_servers/servers.py`, migration `014_consent_grants.sql`, test `backend/tests/test_consent_flow.py`.
- **Target (draft, human may change):** grant flow with OTP to the member's own phone; revoke endpoint; receipt; audit row for grant/revoke. Enforcement in `_member` stays as is.
- **Tests:** `test_s4_grant_requires_otp_from_member_phone`, `test_s4_revoke_blocks_next_read`, `test_s4_expired_otp_rejected`, `test_s4_receipt_has_no_health_data`.
- **Verify:** `verify.sh S-4` PASS = LOCAL part only. Tracker stays `PARTIAL` until H-1 sign-off is recorded.

## P0-F — No path from commit to running image
- **Type:** MIXED (workflow code is LOCAL-written, needs AWS to prove). **Depends:** I-1c (ECR). **Audit:** section 2 P0-F. **Files:** `.github/workflows/release-verification.yml`, new `.github/workflows/build-push.yml`, `backend/Dockerfile`, `web/Dockerfile`, `infra/terraform/services.tf` (image vars).
- **Find:** `grep -n 'production-approval\|smoke\|/v1/meta\|/dev/null' .github/workflows/release-verification.yml`
- **Now:** nothing builds, scans, signs, pushes or deploys images. Smoke test sends `/v1/meta` to `/dev/null`. `production-approval` only prints.
- **Target:** workflow: build once, tag by git SHA, Trivy scan (fail on HIGH/CRITICAL), cosign sign, push to ECR, update ECS service, then compare `/v1/meta` SHA to the released SHA before promotion. `production-approval` uses a GitHub Environment with required reviewers and triggers the ECS update. Least-privilege `permissions:` block; OIDC to AWS (no static keys). Actions pinned by commit SHA.
- **Verify (static):** `verify.sh P0-F` greps: no `/dev/null` on the meta check, `trivy`, `cosign`, `permissions:`, `environment:` present; YAML parses (`python -c 'import yaml,sys;yaml.safe_load(open(sys.argv[1]))'`). Prints `STATIC-OK`.
- **Runtime proof (human):** a real run in a test repo/AWS account (RC-6).
- **Not in scope:** SBOM and audit steps already in `ci.yml`.

## P0-E — Clinical coverage is demo-size and a miss reads as safe
- **Type:** MIXED (code LOCAL; the data source is HUMAN). **Depends:** H-2. **Audit:** section 2 P0-E. **Files:** `backend/sahay/health/catalog.py` (`interactions_between`), `backend/sahay/agent/verify.py` (`interactions_from_database`), `backend/sahay/mcp_servers/servers.py`, web Health tab (`web/app/` grep `interaction`), docs `docs/05-decisions/ADR-0018-medicine-database-decides.md`, test `backend/tests/test_interaction_coverage.py`.
- **Find:** `grep -n 'def interactions_between' -A15 backend/sahay/health/catalog.py`; `grep -rn 'interactions_from_database' backend/sahay`
- **Now:** 17 brands, 7 interaction pairs, 6 analytes. `interactions_between` returns only table hits; silence reads as safe; the verifier treats silence as fine. Lab ranges come per row with no age/sex/pregnancy fallback.
- **Target (code, LOCAL, do now):**
  1. A third state: `interaction_coverage` = `known_interaction | known_no_interaction | coverage_unknown`. A pair with any molecule missing from the database -> `coverage_unknown`.
  2. The answer must say "I cannot check this combination. Ask your pharmacist or doctor." for `coverage_unknown`. The verifier fails an answer that says "no interaction" / "safe" when coverage is unknown.
  3. The web Health tab shows the unknown state.
  4. A pluggable source interface (`InteractionSource`) so a licensed database drops in without changing callers. Keep the curated table as one source.
- **Target (data, HUMAN, not an agent job):** pick and license the source (H-2), clinician signs off the curated tables.
- **Tests:** `test_p0e_unknown_pair_is_coverage_unknown_not_empty`, `test_p0e_verifier_rejects_safe_claim_when_unknown`, `test_p0e_known_pair_still_reported`, `test_p0e_answer_text_asks_pharmacist_when_unknown`, `test_p0e_source_interface_accepts_second_source`.
- **Verify:** `verify.sh P0-E` = LOCAL part PASS. Eval gate green. Tracker `PARTIAL` until H-2 is done.

## Phase 1 exit
LOCAL items PASS. `GLOBAL` PASS. INFRA/HUMAN parts have tracker evidence: D-5/D-6 rehearsed on staging, P0-F run once for real, H-1/H-2/H-3 answered. Section 9 runtime checks done.
