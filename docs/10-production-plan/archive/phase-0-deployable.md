# Phase 0 — Make it deployable (days)

Goal: the stack boots safely and a first staging apply can serve traffic.
Read [agent-protocol.md](agent-protocol.md) first. Work orders below are independent unless `Depends` says so.

Work-order fields: **Type** (LOCAL / INFRA / HUMAN / MIXED), **Depends**, **Files**, **Find** (grep to confirm the audit),
**Now**, **Target**, **Tests** (names must start `test_<id>_`), **Verify**, **Not in scope**.
Line numbers drift. Use the grep, not the line number.

Order: P0-A -> S-1 -> P0-B -> R-12 -> I-7 -> I-1 -> runtime checks (see [runtime-checks.md](runtime-checks.md)).

---

## P0-A — Fail-open environment default
- **Type:** LOCAL. **Depends:** none. **Audit:** section 2, P0-A.
- **Files:** `backend/sahay/config.py` (`env`, `dev_login`, `auth_secret`, `check_settings`), `backend/sahay/main.py` (grep `dev_login`, `dev-login`), new test `backend/tests/test_prod_defaults.py`.
- **Find:** `grep -nE 'env: str|dev_login: bool|auth_secret: str|def check_settings' backend/sahay/config.py` and `grep -n 'dev_login\|dev-login' backend/sahay/main.py`
- **Now:** `env` defaults to `"dev"`, `dev_login` defaults to `True`, `auth_secret` has a public default. A prod deploy with no `SAHAY_ENV` skips every production check.
- **Target:**
  1. `env` default is `"prod"`. Dev needs explicit `SAHAY_ENV=dev`.
  2. `dev_login` default is `False`. The dev-login route is registered only when `env == "dev"`.
  3. `check_settings` fails startup in non-dev when `auth_secret` equals the public default or is shorter than 32 chars.
  4. Local dev still works: README/runbook/compose/tests set `SAHAY_ENV=dev` explicitly where needed (update `backend/tests/conftest.py` only by ADDING an env fixture line; do not edit existing tests).
- **Tests (new):** `test_p0a_empty_env_fails_startup` (empty environment -> building settings/app raises), `test_p0a_dev_env_still_boots`, `test_p0a_dev_login_route_absent_in_prod`, `test_p0a_default_auth_secret_rejected_in_prod`, `test_p0a_short_auth_secret_rejected`.
- **Verify:** `docs/10-production-plan/verify.sh P0-A` = PASS. It also greps that `env: str = "dev"` is gone. Full suite and evals still pass.
- **Not in scope:** changing Terraform, OIDC, other settings defaults.

## S-1 — Raw message may be stored in LangGraph checkpoints before redaction
- **Type:** LOCAL. **Depends:** none. **Audit:** section 3 S-1 (marked "verify", promote to P0 if confirmed).
- **Files:** `backend/sahay/agent/graph.py` (grep `astream`, `guard_in`, `"query"`), `backend/sahay/agent/state.py`, new test `backend/tests/test_checkpoint_pii.py`.
- **Find:** `grep -n 'astream\|ainvoke\|"query"\|def guard_in' backend/sahay/agent/graph.py`
- **Now (audit claim, unproven):** `graph.astream` gets raw `{"query": message}` and redaction happens inside `guard_in`, so checkpoint tables may hold the raw text.
- **Step 1 (prove):** write the test first. Send an Aadhaar-shaped string with a valid checksum (use a number from the existing safety tests, `grep -n aadhaar backend/tests/test_safety.py`) through the agent with a SQLite checkpointer. Read the checkpoint DB (tables `checkpoints`, `writes`) and search all rows (BLOB too) for the raw digits.
  - If raw digits ARE found: test fails -> go to Step 2. Report `CONFIRMED`.
  - If NOT found: report `NOT-REPRODUCED` with the query output. Keep the test (it guards the future). Stop.
- **Step 2 (fix):** redact before the graph input is built, so no raw value reaches the checkpointer. Keep the original text only where a work order needs it (none today). Do not break emergency triage: triage must still see enough text. Add a test that Hinglish and Devanagari emergency phrases still trigger triage after the change.
- **Tests (new):** `test_s1_checkpoint_has_no_raw_aadhaar`, `test_s1_checkpoint_has_no_raw_phone`, `test_s1_emergency_triage_unchanged_after_redaction`.
- **Verify:** `verify.sh S-1` = PASS. `python -m evals.run_evals` must stay `GATE PASSED` with emergency_recall 1.0.
- **Not in scope:** erasure (S-2), outbox payload (S-6).

## P0-B — Terraform stack likely cannot serve traffic
- **Type:** MIXED (LOCAL code + INFRA proof). **Depends:** none. **Audit:** section 2, P0-B. **Files:** `infra/terraform/services.tf`, `infra/terraform/main.tf`, `infra/terraform/variables.tf`, `backend/sahay/obs/` (metric emitter, grep `InFlight`), `backend/sahay/config.py` (`domain_db`).
- Three parts. Do them as three commits-worth of work in one session, report each separately.

### P0-B1 — API cannot reach the internal ALB (port 80)
- **Find:** `grep -n 'from_port\|to_port' infra/terraform/services.tf` and `grep -n 'internal_http' infra/terraform/services.tf`
- **Now:** the `app` SG ingress is TCP 8000-8200. The internal ALB listener is port 80 and uses the `app` SG. API->MCP via ALB is dropped.
- **Target:** give the internal ALB its own SG (preferred) or open 80 from the `app` SG to itself. Keep egress minimal. MCP tasks accept traffic from the internal ALB SG on the MCP port.
- **Verify (static):** `verify.sh P0-B` greps that an ingress rule for port 80 exists with a source of the app SG (or a new `aws_security_group` for the internal ALB). `terraform validate` if `terraform` is installed.
- **Runtime proof (human, INFRA):** after staging apply, API `/readyz` returns 200 and hub tools list is non-empty. Evidence goes in tracker. See RC-1.

### P0-B2 — MCP tasks get no database, and `health_records` is not deployed
- **Find:** `grep -n 'domain_db' backend/sahay/config.py`, `grep -n 'SAHAY_DATABASE_URL\|environment' infra/terraform/services.tf`, `grep -n 'mcp_servers' infra/terraform/variables.tf`
- **Now:** the 4 MCP task definitions set only `SAHAY_ENV`. Each container may use local SQLite seeded with demo data. The 5th server `health_records` is not deployed (it runs in-process in the API).
- **Target:**
  1. Pass `SAHAY_DATABASE_URL` (from the existing `database_url` secret) to every MCP task. Use a role scoped to just the secrets MCP needs (more in S-12).
  2. Code: in prod (`env != "dev"`), starting an MCP server without a database URL must fail startup (`check_settings`). LOCAL test for this.
  3. Either deploy `health_records` as an MCP service (add it to `var.mcp_servers`) or write the in-process choice in `docs/04-system-design/deployment-aws.md` with the reason. Pick one, state which in the report.
  4. Seeds and the daily re-seed must NOT run against Postgres in prod (see SE-1 for the full fix). Here: guard so MCP startup in non-dev never calls the seed/reset path. Test it.
- **Tests (new, LOCAL part):** `test_p0b_mcp_prod_requires_database_url`, `test_p0b_mcp_prod_never_reseeds`, `test_p0b_mcp_dev_still_boots_sqlite`.
- **Verify:** `verify.sh P0-B` = PASS for the LOCAL tests + `STATIC-OK` for the Terraform greps.

### P0-B3 — Autoscaling metric is never emitted; desired count resets
- **Find:** `grep -rn 'InFlightTurnsPerTask' infra backend/sahay`; `grep -n 'aws_appautoscaling' infra/terraform/services.tf`; `grep -n 'ignore_changes' infra/terraform/services.tf`
- **Now:** the policy tracks `Sahay/InFlightTurnsPerTask`. No code emits it. No `ignore_changes` on `desired_count`.
- **Target:**
  1. Interim, safe: change the target-tracking policy to a built-in metric (`ECSServiceAverageCPUUtilization` or ALB `RequestCountPerTarget`). Keep the custom metric as a later item (I-2 adds the emitter).
  2. Add `lifecycle { ignore_changes = [desired_count] }` on `aws_ecs_service.api` (and `mcp` once it has autoscaling).
  3. If you also add an emitter: use CloudWatch EMF to stdout (no new dependency), unit-tested with a captured log line. Optional. Do not add `boto3` for this.
- **Verify:** `verify.sh P0-B` greps: no policy references a metric that nothing emits (script checks `InFlightTurnsPerTask` is either absent from `services.tf` or a matching emitter test `test_p0b_emits_inflight_metric` exists and passes); `ignore_changes` present.
- **Not in scope (all of P0-B):** WAF, RDS Proxy, KMS, Route 53, state backend (I-1).
- **Say in report:** "Not verified at runtime. Needs `terraform plan` and staging apply (RC-1)."

## R-12 — ECS health check couples liveness to dependencies; ALB idle timeout > uvicorn keep-alive
- **Type:** MIXED. **Depends:** none. **Audit:** section 3 R-12. **Files:** `infra/terraform/services.tf` (container `healthCheck`, ALB `idle_timeout`), `backend/Dockerfile` (uvicorn command), `backend/sahay/main.py` (`/healthz`, `/readyz`).
- **Find:** `grep -n 'healthCheck' infra/terraform/services.tf`; `grep -n 'uvicorn\|CMD\|keep-alive' backend/Dockerfile`; `grep -n 'healthz\|readyz' backend/sahay/main.py`
- **Now:** ECS container check hits `/readyz`. A Redis or DB blip fails every task and ECS restarts them all. ALB idle timeout 120s vs uvicorn keep-alive default 5s/75s -> intermittent 502.
- **Target:** ECS container healthCheck uses `/healthz` (process only, no dependency calls). `/readyz` is used only by the ALB target group. uvicorn `--timeout-keep-alive` set above the ALB idle timeout (for example 130). `/healthz` returns 200 with no I/O.
- **Tests (new):** `test_r12_healthz_makes_no_dependency_calls` (break the store and Redis fakes; `/healthz` still 200), `test_r12_readyz_fails_when_dependency_down`.
- **Verify:** `verify.sh R-12`. Script greps: ECS healthCheck command contains `healthz` and not `readyz`; Dockerfile or task command contains `timeout-keep-alive` with a value greater than 120.
- **Runtime proof (INFRA):** staging only. Tracker evidence.
- **Not in scope:** worker count (R-13), graceful shutdown (SE-4).

## I-7 — Demo config and prod provider
- **Type:** LOCAL. **Depends:** P0-A. **Audit:** section 3 I-7. **Files:** `render.yaml`, `infra/terraform/main.tf` and `services.tf` (secrets/env), `backend/sahay/config.py` (provider selection), `docs/04-system-design/deployment-aws.md`.
- **Find:** `grep -n 'DEV_LOGIN' render.yaml`; `grep -rn 'GEMINI_API_KEY\|ANTHROPIC_API_KEY\|LLM_PROVIDER' infra/terraform backend/sahay/config.py`
- **Now:** `render.yaml` sets `SAHAY_DEV_LOGIN=true`. Terraform injects only `ANTHROPIC_API_KEY`, but `SAHAY_LLM_PROVIDER=auto` prefers Gemini if a Gemini key exists.
- **Target:** top of `render.yaml` carries a clear "DEMO ONLY, not production" comment and sets `SAHAY_ENV=dev` explicitly. Terraform sets `SAHAY_LLM_PROVIDER` explicitly (variable, default `anthropic`). In non-dev, `check_settings` fails if provider is `auto`.
- **Tests (new):** `test_i7_prod_rejects_auto_provider`, `test_i7_explicit_provider_boots`.
- **Verify:** `verify.sh I-7`: tests + grep `DEMO ONLY` in `render.yaml`.

## I-1 — Terraform foundations (state, environments, ECR, endpoints, security services)
- **Type:** INFRA (code + validate; apply is human). **Depends:** P0-B. **Audit:** section 3 I-1. **Files:** `infra/terraform/*.tf`, new `infra/terraform/envs/` and `infra/terraform/modules/` as needed, `infra/terraform/README.md`.
- This is large. Split into sub-orders and coordinate changes and dependencies. Each must keep `terraform fmt -check` and `terraform validate` clean when the tool exists.
  - **I-1a Remote state backend.** S3 bucket + DynamoDB lock (bootstrap folder, separate state). `backend "s3"` block in `main.tf`, partial config via `-backend-config`. Static check: `grep 'backend "s3"' infra/terraform/main.tf`.
  - **I-1b Environment separation.** Add `variable "environment"`; prefix or suffix every hard-coded name (`sahay/anthropic-api-key`, `sahay-dlq`, cluster, ALBs) so staging and prod can coexist. Static check: no `name = "sahay/` literal remains without `${var.environment}`.
  - **I-1c ECR.** Repos for api and mcp (immutable tags, scan on push, lifecycle policy). Needed by P0-F. Static check: `aws_ecr_repository` count >= 2.
  - **I-1d VPC endpoints.** ECR api/dkr, S3 gateway, Secrets Manager, CloudWatch Logs. Static check: `aws_vpc_endpoint`.
  - **I-1e KMS + secret rotation.** Customer-managed key for Aurora, Redis, S3, secrets, logs. Rotation for the DB secret. Static check: `aws_kms_key`.
  - **I-1f Security services and logging.** CloudTrail, GuardDuty, Security Hub, Config, WAF rate-based rule and logging, ALB access logs, VPC flow logs. Static check: each resource type present.
  - **I-1g Aurora/Redis topology.** RDS Proxy, second region plan (Aurora Global DB or documented decision), SNS paging topic with subscription (the `alert_sns_topic_arn` default of null means alarms notify nobody), dashboards, AWS Budgets. Static check: `aws_db_proxy`, `aws_budgets_budget`, alarms have `alarm_actions`.
  - **I-1h GPU path** is Phase 3 (L4). Not here.
- **Verify:** `verify.sh I-1` prints `STATIC-OK` per sub-item that has its static check true. Never `PASS`. Human runs `terraform plan` in staging (RC-1) before flipping to DONE.
- **Not in scope:** application code.

## Phase 0 exit
All of: P0-A, S-1, P0-B (LOCAL part PASS, INFRA part has evidence), R-12, I-7 LOCAL PASS. I-1a..I-1c at least `STATIC-OK`. Runtime checks RC-1, RC-2, RC-3 done by a human.
