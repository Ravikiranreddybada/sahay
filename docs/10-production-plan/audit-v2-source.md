# Sahay: Production Architecture Audit (v2, verified against source)

v1 was written from my notes. For v2, six agents re-checked every section against the real code (`backend/sahay`, `infra/terraform`, `.github`, `web`). They cited file and line for each verdict. Their detailed reports are in `audit/` (software-engineering, ml-ai, infra, security, reliability, data-caching).

**Method limits:** static reading only. Nothing was run, planned, applied, load-tested or pen-tested. Items tagged **(verify)** need a quick runtime check, noted in section 9. Model and library names are candidates to benchmark on your data. Legal, regulatory (DPDP, CDSCO) and clinical items need qualified human review.

---

## 0. Verdict

The design is already above "college project": deterministic triage, deterministic verifier, intent-scoped tools with idempotency keys, consent-scoped health records, version-gated KB, outbox plus inbound dedup, WAF and deployment rollback in Terraform, an eval gate with a counterfactual suite, and an incident log.

What keeps it from "operable product" is mostly four things:
1. **It has probably never been deployed as written.** Several Terraform and config gaps would fail a first staging apply (section 2).
2. **Persistence is blocking, unpooled and never reconnects.** This hurts both correctness under failover and latency under load.
3. **Fail-open defaults and lease bugs.** The environment defaults to dev, the turn lock expires mid-turn, and the admission counter resets while turns are running.
4. **Retrieval and clinical data are demo-grade**, and the data lifecycle (retention, erasure, audit) is incomplete.

---

## 1. What v1 got wrong (corrections)

| v1 claim | Reality | Evidence |
|---|---|---|
| P0-7: ECS task/service definitions, ALB, SGs, autoscaling, WAF, Route 53 missing | **They exist.** 62 resources: 2 ALBs, listeners and rules, 3 SGs, WAFv2 with 2 managed groups, ECS tasks and services with deployment circuit breaker and rollback, autoscaling, optional Route 53. | `infra/terraform/services.tf` |
| P0-2: dev-login may be live in prod, unrate-limited | Rate-limited, only serves the demo personas and `ops`, and boot aborts if on outside dev. The real hole is the *default* (see P0-A). | `main.py:62-67,186-199` |
| SE-4: no API versioning | Routes are under `/v1`. Gap is only an OpenAPI diff in CI. | `main.py` |
| P0-5: no migrations, prod can reseed or DROP | A plain-SQL runner, `schema_migrations` table and 4 SQL files exist. Reseed and `DROP TABLE` are SQLite-only. Real gaps: no rollback tooling, no lock, no checksums, no FK/index coverage. | `outbox.py:132-147`, `store.py:55-60,229-238` |
| SEC-3: no CSRF, no request-size limits | CSRF is covered (`__Host-` cookie, SameSite=Strict, Origin check). Size limits exist but buffer the body first. | `oidc.ts`, `api/[...path]/route.ts:27-33`, `main.py:162` |
| §9: add CSP and security headers | Already present (CSP, HSTS preload, XFO, COOP/CORP). | `web/next.config.ts:3-12` |
| P0-9/ML-10: no fairness/counterfactual evals | Counterfactual suite (15 cases, hard gate 100%) and an emergency-recall==1.0 hard gate exist. | `evals/counterfactual.yaml`, `run_evals.py:31` |
| "141 variants" | Counterfactual expansion, not 141 distinct cases. Distinct: 78 + 24 + 15. | evals |
| ML-5: no retrieval eval | recall@5 and MRR are tracked. Gap is per-intent breakdown. | `run_evals.py:181` |
| ML-4: no query rewrite | Classifier already returns `search_query`. | `graph.py:179` |
| DE-6: consent/profile cache goes stale | No such cache exists. Consent is read live. | `servers.py:325,373` |
| P0-3 implied all Redis failure paths fail open | Limiter fails open, **admission fails closed**. Mixed policy. | `redis_backends.py:60-62,97-100` |
| P0-8: CI doesn't test/scan | CI already runs pytest, offline evals, pip-audit with SBOM, npm audit with SBOM, tsc, next build, terraform fmt/validate, compose build. What's missing is image build/scan/push/deploy. | `ci.yml` |

---

## 2. P0: fix before a real client deployment

### P0-A. Fail-open environment default (Security) *new*
`env` defaults to `"dev"`, `dev_login` defaults to `True`, and `auth_secret` has a known default (`config.py:17,66`). If `SAHAY_ENV` is forgotten in a prod deploy, every production check in `check_settings` is skipped and dev-login is live with a public signing secret.
**Fix:** default `env="prod"`, require an explicit `SAHAY_ENV=dev`, register dev-login only when `env=="dev"`, and add a CI test that boots with an empty environment and expects startup failure. Smallest change on this list, highest impact.

### P0-B. The Terraform stack likely cannot serve traffic as written (Infra) *new*
Three issues, each probably enough to fail a first staging smoke test:
1. **Network path (verify).** The internal ALB uses the `app` SG, which only allows TCP 8000–8200. The API calls the internal ALB on port 80, so API→MCP is dropped, `hub.tools` is empty, `/readyz` returns 503, and every API task is marked unhealthy.
2. **MCP databases.** The 4 MCP task definitions get no `SAHAY_DATABASE_URL` (verify `settings.domain_db` default). Each task would run its own container-local SQLite seeded with demo data and re-seeded daily, so a write on one task is invisible on its sibling. The fifth server, `health_records`, isn't deployed at all and runs in-process in the API.
3. **Autoscaling is dead.** The policy tracks `Sahay/InFlightTurnsPerTask`, but nothing emits it (no boto3, no EMF). The fleet stays at 6 tasks, and without `ignore_changes` every `terraform apply` resets the count.

**Fix:** open port 80 from the app SG to itself (or give the internal ALB its own SG), pass the DB secret to MCP tasks with scoped roles and deploy `health_records` (or document the in-process choice), emit the metric via EMF or an ADOT sidecar (interim: ALB `RequestCountPerTarget` or CPU), and add `lifecycle { ignore_changes = [desired_count] }`. Validate with a real `terraform plan` and staging apply.

### P0-C. Redis turn lock expires mid-turn (Reliability) *new*
`redis.lock(timeout=30, blocking_timeout=5)` is never renewed (`graph.py:453`). Turns can exceed 30s (LLM retries alone can take about 2 minutes). A second turn then enters the same thread, which is exactly the double-write the lock exists to prevent. When the first turn finishes, lock release raises `LockNotOwnedError` after the answer was produced. `LockError` on acquire is also uncaught, so the user gets a broken stream, and the admission slot is held while waiting.
**Fix:** auto-renewing lock, catch `LockError` and return a "busy" answer, bound the wait, take the lock before the admission slot, and propagate a deadline so no step starts that can't finish (RE-2).

### P0-D. Persistence blocks the event loop and never reconnects (Software/Data) *merges P0-6, SE-N1, SE-N2, reliability N4/N9*
- Five stores each hold **one** long-lived `psycopg.connect` behind a `threading.Lock`: traces, handoffs, inbound jobs, outbox, domain store. `psycopg-pool` is a declared dependency but is never imported.
- Calls are blocking and made from async handlers (`traces.list`, `handoffs.create`, `OutboxWorker`), so a slow query stalls every SSE stream on that replica.
- No rollback or reconnect: after an exception the connection stays in an aborted transaction, and after an Aurora failover or idle kill every call on that store fails until restart. `/readyz` opens a new connection per probe.

**Fix:** `psycopg_pool.AsyncConnectionPool` per process with a `check` callback, sized from Aurora `max_connections / replicas`, plus RDS Proxy. Rollback on exception. Remove the thread locks. One work item.

### P0-E. Clinical coverage is demo-size, and a miss reads as safe (ML/Domain)
17 brands, 7 interaction pairs, 6 analytes. `interactions_between` returns only table hits (`catalog.py:129`), so an uncovered pair produces silence, and the verifier's `interactions_from_database` check treats silence as fine. Lab reference ranges come per row from the lab, with no age, sex or pregnancy fallback.
**Fix:** integrate a licensed or open drug database (RxNorm/RxNav, openFDA, DrugBank licensing, and an Indian brand-to-molecule source). Add a mandatory **"interaction coverage unknown"** state surfaced to the user. Put curated tables under clinical review sign-off.

### P0-F. No path from commit to running image (CI/CD)
Nothing builds, scans, signs, pushes or deploys images. There are no ECR repos in Terraform. The release workflow validates a 40-hex SHA and runs evals, but the staging smoke test never checks that staging runs that SHA (`/v1/meta` output goes to `/dev/null`), and the `production-approval` job only prints a message.
**Fix:** build once, tag by SHA, Trivy scan, cosign sign, push to ECR, deploy via ECS with the SHA compared against `/v1/meta` before promotion. Make approval actually trigger the ECS update.

---

## 3. P1: needed in the first quarter

### Security and compliance
| ID | Finding | Fix |
|---|---|---|
| S-1 **(verify)** | Raw message may be persisted in LangGraph `checkpoint_writes` before redaction. `graph.astream` receives raw `{"query": message}` and redacts only in `guard_in`. This would contradict INC-014. | Test with an Aadhaar-shaped string and query the checkpoint tables. Fix by redacting before `astream`. Promote to P0 if confirmed. |
| S-2 | **Erasure is incomplete and can report success while data remains.** It deletes checkpoints, traces and feedback, but not handoffs (with `packet.last_message`), outbox (body, phone), inbound dedup, idempotency results or reminder logs. Failed `adelete_thread` calls are swallowed. A thread whose trace never saved is never found. No step-up auth. | One erase routine covering every user-keyed table, per-store status in the response, retry job, and a test that fails when a new user-keyed table isn't registered. Export has matching gaps (feedback, handoffs, outbox, family-member records). |
| S-3 | **Erasure deletes the access trail.** Reads of family health records are recorded only in traces, and `delete_user` removes them. | Append-only `access_audit` table (actor, subject member, scope, tool, time), pseudonymised rather than deleted on erasure. |
| S-4 | **Consent has no provenance.** Non-self members (for example `M-2001`) have no account, and no grant, view or revoke endpoint exists. `consents` rows come only from seed. Enforcement itself (`_member`: unexpired, unrevoked, scoped, fail-closed) is correct. | Grant flow with OTP to the member's own phone, revoke, receipt, audit-log entry. Needs legal review. |
| S-5 | Auth lifecycle: no `jti` denylist, logout only deletes cookies (no IdP `end_session`, no revocation), no refresh flow, stolen token valid until `exp` (cap 8h). | Redis `jti` denylist in `verify_oidc`, RP-initiated logout, short access tokens plus refresh. |
| S-6 | PII leaks around the redactor: outbox `payload` stores full reply and recipient phone in clear; handoff `packet.error = str(exc)[:300]` is unredacted; regex misses names, addresses, DOB, MRN. | Redact error text, encrypt or tokenise outbox payload, add an NER pass (Presidio-style, multilingual). |
| S-7 | `_member` silently takes the first match when a term hits several members ("son" twice). No cross-account leak, but the user can get another family member's advice. | Raise `ToolError` listing the options and ask. |
| S-8 | `whatsapp_verify_token` default `sahay-dev-verify` isn't rejected outside dev and is compared with `==`. | Add to `check_settings`, use `hmac.compare_digest`. |
| S-9 | No IP-based rate limit. Limiter keys on `sub`. Unauthenticated routes are unlimited. uvicorn runs without `--forwarded-allow-ips`, so `client.host` is the proxy and even the dev-login limit is one shared bucket. | WAF rate-based rule, trusted-proxy config, per-IP limits on unauthenticated routes. |
| S-10 | No per-user token or cost budget (OWASP LLM04). Only a 2000-char message cap, 30 req/min and 4 tool steps. | Per-user daily token and cost budgets with alerts. |
| S-11 | Request-size middleware reads the whole body first. | Enforce at ALB/WAF, streaming byte count at ASGI. |
| S-12 | Data-security-group and IAM: `data` SG opens 5432–6379 (about 1,000 ports). MCP tasks use the API's exec and task roles (all secrets, SQS, S3). Hub→MCP is plain HTTP with one shared static bearer. | Two SG rules, per-service roles, per-service tokens and rotation, TLS or Service Connect mTLS. |

### Reliability
| ID | Finding | Fix |
|---|---|---|
| R-1 | **Admission counter TTL is set only on the first INCR** (`redis_backends.py:32`). It expires 120s after creation regardless of in-flight turns, so the cap resets mid-flight and can be exceeded by up to 2x, then DECRs clamp at 0. | ZSET of per-turn leases (score = expiry), count with `ZREMRANGEBYSCORE` plus `ZCARD`. |
| R-2 | **Rate limiter fails open to a per-replica bucket**, so the effective limit is Nx. Refill uses client `time.time()`. `_b` dict never evicts. | Fail closed with `limit/N_expected` for LLM paths, use Redis `TIME`, evict idle keys. |
| R-3 | **Breaker can stick half-open forever.** `_half_open_probe` is only cleared by success or failure, and `router.py:93` catches only `LLMError, TimeoutError`, so a cancelled probe (client disconnect) permanently blocks that model. Also each retry attempt records a failure, so one request burns 3 of the 5 allowed. | try/finally on the probe, record failure on any exception, count per request, add sliding-window and slow-call rate. |
| R-4 | **Outbox send has no timeout vs the 30s lease** (`worker.py:36`), so a slow provider call outlives the lease and a second worker re-sends. Duplicate WhatsApp message. | `wait_for(sender, 0.8*lease)` plus a provider idempotency key. |
| R-5 | **Outbox retries forever** (backoff capped at 1h) with no dead-letter or alert. Inbound jobs do dead-letter at 5. | `dead` state after N attempts, sweeper, alert. |
| R-6 | **Lost lease crashes the inbound worker and doesn't stop the turn.** `run_worker.py:22-24` raises in the heartbeat, `:55` only swallows `CancelledError`, so the process dies, and the running turn continues, possibly duplicating work. | Heartbeat sets a flag or cancels the handler, fence outbound writes by lease. |
| R-7 | **Failure path can itself fail.** `_failed_turn` calls `handoffs.create` outside a try. If the DB caused the original failure, the "never a 500" handler throws. | Guard with try/except, fall back to a static message. |
| R-8 | No timeout hierarchy or propagated deadline (layered timeouts exist: LLM 20s per attempt, tool 5s, lock 30s). Worst case per LLM call is about 2 minutes. | Edge 60s → turn 45s → LLM 20s → tool 5s, deadline passed through the graph. |
| R-9 | No retry budget, bulkheads or priority load shedding. No semaphore anywhere. Hub only handles `TimeoutError` (other transport errors propagate), and there is no per-server breaker. | Global retry budget, per-dependency semaphores, shed smalltalk first, never shed emergency triage. |
| R-10 | Degradation: per-call fallback (primary → fallback → offline, marked `degraded`) already exists. What's missing is a controller that moves global L0–L4 from breaker, latency and error state. | `DegradationController` publishing the level via Redis, with fault-injection tests. |
| R-11 | SLOs documented but not computed. Only 2 CloudWatch alarms. | Recording rules, burn-rate alerts (1h/5m, 6h/30m), alarm-to-runbook links. |
| R-12 | ECS and ALB: `/readyz` used as the ECS container check couples liveness to dependencies, so a Redis or DB blip restarts every task at once. ALB idle timeout (120s) exceeds uvicorn keep-alive (75s), giving intermittent 502s. | `/healthz` for ECS, `/readyz` for the ALB only. uvicorn keep-alive above 120s. |
| R-13 | `WEB_CONCURRENCY=2` on a 2 GB task doubles per-process state (index, cache fallback, breakers, local buckets), halves memory headroom, doubles the fail-open multiplication. | One worker per task, scale by task count. |

### Data and caching
| ID | Finding | Fix |
|---|---|---|
| D-1 | **Cache namespace fills with expired entries and stops caching.** `put` extends the key TTL on every write while entries carry their own `exp`, and `hlen` counts expired ones. At 5000 `put` silently returns forever (`redis_backends.py:129-154`). | Per-entry keys with `SET EX`, or trim in `put`. |
| D-2 | **Shared cache safety rests on one allow-list.** `CACHEABLE_INTENTS` plus `not tool_results` (`graph.py:375`). It includes claim_status, lab_booking and consult_booking, which are tool-driven. If a tool step is skipped or errors, a draft with one user's details could be served to others. | Hard check at `put`, unit test that fails if a per-user fixture reaches `put`, consider restricting to `policy_faq` and `refund_cancel`. |
| D-3 | Cache key has no language, tenant or channel. A Hinglish question can hit an English answer, and WhatsApp strips citations. | Add them to the namespace. |
| D-4 | Semantic cache is O(n) per lookup: `hgetall`, `json.loads` of the whole namespace, matrix rebuild per get, vectors as JSON lists (about 10x memory). Embedding and parsing run synchronously inside `async` methods and block the loop. No stampede protection. | Vector index (Redis Stack/pgvector), single-flight lock, `run_in_executor`. |
| D-5 | **Missing indexes.** Only `users(phone)` and `reminders(active, child_id)`. Every per-user tool call seq-scans orders, lab_bookings, claims, surgeries, children, vaccine_doses, medications, lab_results, consents, members, appointments, reminder_log. | New migration, `CREATE INDEX CONCURRENTLY`. |
| D-6 | **Dates stored as TEXT**, compared as strings (including consent expiry, `servers.py:330`). No FKs or CHECKs. | `DATE/TIMESTAMPTZ`, FKs, CHECKs. |
| D-7 | **No retention anywhere.** Traces (raw user text and full span tree), feedback, handoff packets, outbox, `inbound_seen`, idempotency, `reminder_log`. Conflicts with DPDP purpose limitation. | Retention job per table, daily trace partitions with partition drop. |
| D-8 | Index `build()` reads state outside `_build_lock`, so two concurrent reloads can mis-copy vectors. Each replica builds its own index and `kb_version`, so rolling deploys split cache namespaces. | Hold a build mutex, swap one immutable snapshot, publish a versioned index artifact. |
| D-9 | Trace write is synchronous under a global lock, and ops reads contend with it. `traces.list` has no pagination or user filter. | Async queue and batch insert, keyset pagination, `(user_id, thread_id)` index. |
| D-10 | Redis: only `from_url` timeouts are set. No `max_connections`, `health_check_interval`, `retry_on_timeout`, AUTH, KMS, snapshots or parameter group. Rate-limit and admission keys share an instance with cache, so cache growth can evict them under an `allkeys-*` policy. | Pool settings, `volatile-lru`, separate instances or strict prefixes, AUTH, KMS. |
| D-11 | The S3 trace bucket, 3 SQS queues and their grants have no code behind them (`tracing.py` says "S3 parquet" but there is no boto3). Postgres trace retention is therefore unbounded. | Either build the cold path or remove the resources. |

### Software engineering
| ID | Finding | Fix |
|---|---|---|
| SE-1 | Four SQLite/Postgres pairs. Postgres domain store subclasses the SQLite one and the seed/reset code stays callable in prod. | Shared repository interface and contract tests against both, or SQLite for unit tests only. Move seeds out of the production module. |
| SE-2 | No structured logging or correlation IDs (stdlib logging only). Trace IDs exist but aren't bound to logs. | `structlog` with `request_id`, `thread_id`, `trace_id`, propagate `traceparent` to MCP. |
| SE-3 | SSE has no heartbeat, event ids or resume. | 15s heartbeat comments, `Last-Event-ID` resume. |
| SE-4 | Graceful shutdown partial: lifespan closes resources, but no in-flight drain, no `stopTimeout`, no uvicorn graceful timeout. | SIGTERM handler, drain with deadline, match ECS `stopTimeout`. |
| SE-5 | No ruff/mypy/import-linter gates in CI (`noqa: BLE001` implies ruff locally). No lockfile (`>=` pins), `pip-audit` runs on the dev env not the prod image, Actions pinned by tag, no `permissions:` block. | Lockfile, scan the image, pin by SHA, least-privilege token. |
| SE-6 | Migration runner takes no advisory lock and sits in the outbox module. Two migration systems (SQL files plus checkpointer `setup()`). | Lock the runner, consider Alembic. |
| SE-7 | `chat_confirm` calls private `agent._pending`, rebuilds the `sub:thread_id` key by hand, and the pending-check is duplicated across two routes. | Expose `agent.has_pending(user_id, thread_id)`, extract a dependency. |
| SE-8 | `main.py` is 499 lines with about 30 routes. | Split into routers. |
| SE-9 | Typed error hierarchy missing. The `except Exception` blocks are mostly deliberate and commented. | `SahayError` taxonomy mapped to HTTP codes. |

### ML and AI
| ID | Finding | Fix |
|---|---|---|
| M-1 | `HashingEmbedder` (1024-dim, hand synonym layer) and brute-force `vectors @ qv` in-process, per replica. | See L4 plan (section 6). Keep hashing as the offline fallback. |
| M-2 | No cross-encoder reranker. | bge-reranker-v2-m3 on top-20 → top-5. |
| M-3 | **No `temperature` set anywhere**, so plan and answer outputs are not pinned and evals aren't reproducible. | Set explicit sampling for each call. |
| M-4 | Prompt version is a hand-typed string (`v4`) used as cache namespace. A prompt can change without a bump. | Hash the four prompt files into `prompt_version`. |
| M-5 | Eval tolerance 0.02 on 78 cases is about 1.5 cases, i.e. noise. Held-out is reported, not gated. | Bootstrap CIs, gate on per-slice thresholds. |
| M-6 | Eval set is small (78 + 24 + 15 distinct) with no per-language slices. Emergency recall is tested on a small positive set. No Indic language beyond Hinglish/Devanagari. | Grow to 1,000+ stratified by intent, language, severity, persona. Emergency recall per language with false negatives reported separately. |
| M-7 | Both Gemini tiers default to `gemini-3.5-flash-lite` (`config.py:31-32`), so the "smart" tier has no quality headroom on the Gemini path. **(verify)** the model ID exists for your entitlement. | Set a real smart tier, or collapse the tiers. |
| M-8 | No shadow or A/B for prompts or models, no judge for open-ended quality, no feedback-to-eval loop. Confidence routing exists (`schemas.py:43`, `graph.py:189`) but thresholds aren't calibrated. | Shadow-run on a traffic sample, calibrate and measure abstention, weekly feedback triage into new eval cases. |
| M-9 | No vision/OCR path for prescriptions and lab PDFs. | VLM plus human confirmation before anything is saved to a health record. |

### Infra, DevOps and observability
| ID | Finding | Fix |
|---|---|---|
| I-1 | **Missing in Terraform:** remote state backend (state is local), environment separation (all names hardcoded, so staging and prod can't coexist), ECR, VPC endpoints (all ECR/S3/Secrets/CloudWatch traffic via NAT), customer-managed KMS, secret rotation, CloudTrail/GuardDuty/Security Hub/Config, WAF rate rule and logging, ALB access logs, VPC flow logs, Aurora Global DB or any second region (despite RPO ~1s / RTO 30 min), RDS Proxy, SNS paging (variable defaults to null so alarms notify nobody), dashboards, AWS Budgets, any GPU path. | Modules plus per-environment state. |
| I-2 | **No metrics or trace path.** `/metrics` needs ops OIDC with MFA, so Prometheus can't scrape. No `SAHAY_OTLP_ENDPOINT` is set and no collector exists, so prod exports nothing. | Internal-only metrics port or scoped service credential, deploy a collector (ADOT, Tempo or Langfuse). |
| I-3 | Observability as code absent: no dashboards, no alert rules, no canaries (staging smoke is 3 curls), runbooks not linked to alarms. | Grafana as code, SLO alerts to paging, per-language synthetic canaries including an emergency phrase. |
| I-4 | Container hardening partial: backend is non-root but not multi-stage, base image not digest-pinned, `evals/` shipped in the prod image, no `.dockerignore` in either context (web does `COPY . .`, so `.env.local` enters the build stage). ECS tasks lack `stopTimeout`, `readonlyRootFilesystem`, `initProcessEnabled`. MCP services have no deployment circuit breaker or autoscaling. | Multi-stage, digests, `.dockerignore`, task hardening. |
| I-5 | Data stores: Redis has no AUTH or ACL, no KMS, no snapshots. Aurora uses the default KMS key, no Performance Insights or log exports, no reader autoscaling. S3 uses AES256 with no versioning or TLS-only policy. | Harden in Terraform. |
| I-6 | WAF CommonRuleSet body-size rule (about 8 KB) can block large chat or history POSTs. CSP uses `script-src 'self'` with no nonce, which may break Next.js hydration. | Test both in a real browser and with real payloads. |
| I-7 | `render.yaml` sets `SAHAY_DEV_LOGIN=true`. Terraform injects only `ANTHROPIC_API_KEY` though `config.py` prefers Gemini when configured. | Keep `render.yaml` clearly demo-only, make the prod provider explicit. |

---

## 4. P2/P3 (maturity)

- **Security:** `get_trace` calls `verify_principal` synchronously in an async handler (cold JWKS fetch blocks the loop). Backend JWKS path is hardcoded while the web app uses discovery, so the two disagree on some IdPs (Keycloak). The API accepts any valid JWT with the configured audience, and the web app falls back to `OIDC_CLIENT_ID` as the audience, so an ID token could satisfy the API. WhatsApp numbers map to accounts by `users.phone` with no ownership verification (SIM-swap or recycled number can confirm writes via YES). Checkpoint key `sub:thread_id` collides if IdP subs contain `:`. `/readyz` is unauthenticated and returns component detail. CORS always allows localhost origins. `SaMD`/CDSCO wording needs regulatory advice.
- **Software:** `Settings().cors_origins` read at import time. App version hardcoded. `/v1/meta` leaks the `dev_login` flag. List endpoints have `limit` but no cursor. Model names and prices hardcoded. No feature flags.
- **Reliability:** single serial worker loop handles inbound, outbound and reminders in one loop, reminder sweep opens a blocking connection on the event loop, and any exception in `dispatch_once` or `sweep` ends the process. Inbound is at-least-once: a crash after the reply is written but before `finish` re-runs the whole turn. DR and chaos are untested.
- **Data:** BM25 loops over every document per term (fine at hundreds of chunks). Outbox `mark_sent` after provider success can double-send on a crash (document at-least-once, use provider idempotency keys). Migration numbering skips 004–009 and has no checksum.
- **Frontend:** `page.tsx` is about 700 lines, needs components, tests (Vitest, Playwright on the confirm-write and emergency paths), an accessibility audit, i18n and offline/reconnect states.

---

## 5. Checked and clean (don't spend time here)

No SSRF (all outbound targets fixed or from config). No SQL injection found (all queries parameterized). Thread, trace and feedback IDOR checks hold. Health-record endpoints go through the same hub and consent checks as chat. Webhook HMAC enforced outside dev with durable inbound dedup. OIDC web flow is sound (PKCE S256, constant-time state and nonce, HTTPS-only, local-only `returnTo`, MFA `amr` for ops on web and API). Logs contain thread ids, error classes and exception text, not message bodies (exception text is the one caveat). Outbox claim query, SKIP LOCKED, lease and backoff are sound.

---

## 6. L4 GPU plan (24 GB; all model names are unbenchmarked candidates)

- **TEI:** BGE-M3 (dense plus sparse) and bge-reranker-v2-m3, about 3–4 GB VRAM together.
- **vLLM:** one 8B-class instruct model in bf16, or a 14B–32B-class model at 4-bit (AWQ), for classify, rewrite and plan turns. Guided JSON decoding replaces most repair turns. Not 70B-class.
- **Router:** add a `local` tier with its own breaker and the chain local → hosted → offline. A single L4 is a single point of failure, so keep the hosted lane live.
- **Fargate has no GPU.** You need EC2 capacity providers or a separate host, behind an internal ALB, with a health check that runs a real inference.
- **Embedder changes:** `embed.py` already carries an embedder `id`, so rebuild the index on mismatch.
- **Retrieval storage:** pgvector HNSW in the existing Aurora, and Postgres FTS (or OpenSearch) for BM25, so there is one source of truth and no per-replica drift.
- **Bake-off first:** run your golden and held-out sets on 2–3 candidates, and measure Hinglish and Devanagari emergency recall per candidate before choosing.
- Distil the intent classifier into a small multilingual encoder using eval cases plus labelled traffic.

---

## 7. Roadmap (revised)

**Phase 0: make it deployable (days)**
P0-A (env default), P0-B (SG port, MCP DB and `health_records`, autoscaling metric plus `ignore_changes`), R-12 (health checks, keep-alive), I-1 state backend and env parametrization. Run a real `terraform plan` and staging apply. Verify S-1 and the two verify items in section 9.

**Phase 1: safe to launch (weeks 1–4)**
P0-C (lock), P0-D (async pooled persistence), P0-E (coverage-unknown state, then database integration), P0-F (build, scan, push, deploy with SHA check), R-1 to R-7, D-1 to D-3, D-5 to D-7, S-2 to S-4, S-7 to S-9, M-3, M-4.

**Phase 2: operable (weeks 5–10)**
SE-2 structured logging, I-2 and I-3 metrics path, dashboards, burn-rate alerts and canaries, R-8 to R-11 deadlines, budgets, bulkheads and degradation controller, SE-3 and SE-4 SSE and shutdown, D-4 and D-8 to D-10 cache and index fixes, S-5, S-10 to S-12.

**Phase 3: quality leap on the L4 (weeks 8–14)**
TEI and reranker, pgvector HNSW, local vLLM lane behind the router, classifier distillation, eval expansion to 1,000+ with per-language slices and bootstrap gating (M-5, M-6), shadow runs (M-8).

**Phase 4: maturity (quarter 2+)**
Warehouse and feedback loop, prompt optimization, chaos game days, Aurora Global drill, document ingestion (M-9), mTLS, repository abstraction cleanup, frontend test and accessibility work.

---

## 8. Keep (already senior-level)

Deterministic triage and verifier, intent-scoped tools with idempotency keys, schema scoping that hides `user_id` from the model, consent enforcement in `_member`, version-gated KB, grounding that excludes chat memory, outbox plus inbound dedup, WAF and TLS-only edge, ECS deployment rollback, privacy-by-default span attributes, counterfactual and emergency-recall eval gates, SBOM and vulnerability gates in CI, and the incident-log culture.

---

## 9. Runtime checks still needed

1. `terraform plan`, then a staging apply, to confirm the internal-ALB port-80 drop and MCP database wiring.
2. Send an Aadhaar-shaped test string and inspect the LangGraph checkpoint tables for the raw value (S-1).
3. Confirm `settings.domain_db` default and whether `check_settings` guards MCP tasks without a database URL.
4. Confirm `gemini-3.5-flash-lite` is a valid model ID for your entitlement (M-7).
5. Test the WAF body-size rule and the CSP against the real web app.
