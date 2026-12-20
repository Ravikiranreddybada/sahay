# Local Runbook

Follow the [README quickstart](../../README.md#run-locally) for the locked, key-free sample stack.

## Tests and evals

From the repository root, after installing the runtime lock in the quickstart:

```bash
.venv/bin/pip install -e "backend[dev]"
cd backend
SAHAY_DATABASE_URL= SAHAY_REDIS_URL= SAHAY_LLM_PROVIDER=offline ../.venv/bin/pytest -q -rs
SAHAY_DATABASE_URL= SAHAY_REDIS_URL= SAHAY_LLM_PROVIDER=offline ../.venv/bin/python -m evals.run_evals
SAHAY_DATABASE_URL= SAHAY_REDIS_URL= SAHAY_LLM_PROVIDER=offline ../.venv/bin/python -m evals.run_evals --set heldout
```

For dedicated local integration services, set both `SAHAY_TEST_PG_URL` and
`SAHAY_TEST_DATABASE_URL` to a disposable PostgreSQL test database with pgvector.
Set `SAHAY_TEST_REDIS_URL` to a disposable Redis instance. Keep demo and production URLs out of tests.

To start the Compose stack, run `docker compose up --build` at the repository root with a running Docker daemon.
For provider-backed checks, set `SAHAY_LLM_PROVIDER=gemini` and `GEMINI_API_KEY`, or
`SAHAY_LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY`. Prefer an isolated SQLite data directory for evals.

## Try it
```bash
TOKEN=$(curl -s localhost:8000/v1/auth/dev-login -H 'content-type: application/json' -d '{"persona":"U1001"}' | jq -r .token)
AUTH="authorization: Bearer $TOKEN"

curl -s localhost:8000/v1/chat -H "$AUTH" -H 'content-type: application/json' \
  -d '{"message":"Where is my order ORD-1042?"}' | jq .answer

# write flow: needs confirmation
curl -s localhost:8000/v1/chat -H "$AUTH" -H 'content-type: application/json' \
  -d '{"thread_id":"demo-1","message":"Cancel order ORD-1043"}' | jq '.status, .pending_action'
curl -s localhost:8000/v1/chat/confirm -H "$AUTH" -H 'content-type: application/json' \
  -d '{"thread_id":"demo-1","approved":true}' | jq .answer

# WhatsApp + reminders (ops; `simulate` exists only in dev and demo; in dev `ops` needs no key unless SAHAY_OPS_KEY is set). The demo members' numbers are pre-linked.
OPS=$(curl -s localhost:8000/v1/auth/dev-login -H 'content-type: application/json' -d '{"persona":"ops"}' | jq -r .token)
curl -s localhost:8000/v1/channels/whatsapp/simulate -H "authorization: Bearer $OPS" -H 'content-type: application/json' \
  -d '{"phone":"919800000001","text":"Where is my order ORD-1042?"}' | jq '.replies[0].body'
curl -s -XPOST localhost:8000/v1/reminders/run -H "authorization: Bearer $OPS" | jq
```

## WhatsApp linking and confirmation
```bash
# link another number: get a code as the member, then send it "from" that phone
curl -s -XPOST localhost:8000/v1/me/whatsapp/link-code -H "$AUTH" | jq .send     # "LINK ABCD2345"
```
A write over WhatsApp is confirmed only with the 6-digit code printed in that prompt
(`YES 123456`, or the Yes button). A bare "yes" or an old button re-asks with a new code.

## Family consent in dev
Codes are not sent anywhere. The fake sender appends them to `backend/var/fake_otp.jsonl`.
The demo family members' phones are pre-registered; others are added with
`POST /v1/ops/members/{member_id}/contact`. No real OTP provider is built, so outside dev the
consent request flow is unavailable.

## Feature flags
Both are **off** by default (the public demo's `render.yaml` turns both on). Set the environment variable, or the Redis key for a running fleet.

| Flag | Environment | Redis key | Effect |
|---|---|---|---|
| `retention` | `SAHAY_FLAG_RETENTION=1` | `sahay:flag:retention` | Deletes rows older than the `SAHAY_RETENTION_*_DAYS` settings |
| `disclaimer_gate` | `SAHAY_FLAG_DISCLAIMER_GATE=1` | `sahay:flag:disclaimer_gate` | Chat asks the member to accept the notice first (draft wording) |

Run retention once by hand (it still respects the flag):
`cd backend && SAHAY_FLAG_RETENTION=1 ../.venv/bin/python -m sahay.store.retention`

## Settings added with Phase A
All are prefixed `SAHAY_` and defined in `backend/sahay/config.py`.

| Group | Settings (defaults) |
|---|---|
| Outbox / worker | `OUTBOX_LEASE_S` (30), `OUTBOX_MAX_ATTEMPTS` (8), `WORKER_METRICS_PORT` (0 = off) |
| WhatsApp | `WHATSAPP_LINK_REQUIRED` (true; must stay true outside dev), `WHATSAPP_LINK_CODE_TTL_S` (600), `WHATSAPP_NONCE_TTL_S` (300) |
| Retention (days) | `RETENTION_TRACES_DAYS` (30), `RETENTION_FEEDBACK_DAYS` (90), `RETENTION_HANDOFFS_DAYS` (30), `RETENTION_OUTBOX_DAYS` (30), `RETENTION_INBOUND_SEEN_DAYS` (7), `RETENTION_INBOUND_JOBS_DAYS` (7), `RETENTION_IDEMPOTENCY_DAYS` (7), `RETENTION_REMINDER_LOG_DAYS` (90), `RETENTION_ACCESS_AUDIT_DAYS` (365) |
| Retention (job) | `RETENTION_BATCH_SIZE` (500), `RETENTION_MAX_BATCHES` (200), `RETENTION_INTERVAL_S` (3600) |
| Privacy | `REAUTH_MAX_AGE_S` (600), `ERASURE_ATTEMPTS` (3), `AUDIT_PSEUDONYM_KEY` (unset = derived from the auth secret) |
| Consent | `OTP_PROVIDER` (auto: fake in dev, none elsewhere), `CONSENT_OTP_TTL_S` (600), `CONSENT_OTP_MAX_ATTEMPTS` (5), `DISCLAIMER_TEXT` (draft) |
| Public demo (`SAHAY_ENV=demo`) | `OPS_KEY` (unset = read-only operations), `DEMO_SANDBOX` (on in demo), `DEMO_SANDBOX_TTL_S` (46800), `DEMO_SANDBOX_MAX` (500), `LLM_DAILY_CALL_LIMIT` (0 = off), `LLM_DAILY_CALL_LIMIT_PER_USER` (0 = off), `UPLOAD_MAX_REQUEST_BYTES` (4300000) |
| Network | `TRUSTED_PROXY_CIDRS` (empty), `IP_RATE_LIMIT_PER_MIN` (60), `WEBHOOK_IP_RATE_LIMIT_PER_MIN` (1200) |
| Medicine data | `DRUG_CATALOG_PROVIDER`, `INTERACTION_SOURCE` (`module:attribute`; unset = curated demo tables) |
| Model sampling | `LLM_TEMPERATURE_DETERMINISTIC` (0.0), `LLM_TEMPERATURE_ANSWER` (0.2); not sent to Anthropic (see tech stack) |

## Production storage locally
```bash
# Postgres checkpoints (any local Postgres 14+)
export SAHAY_DATABASE_URL=postgresql://sahay@127.0.0.1:5432/sahay
# Redis limiter + semantic cache + turn locks
export SAHAY_REDIS_URL=redis://127.0.0.1:6379/0
cd backend && ../.venv/bin/python -m sahay.channels.migrate_outbox   # all migrations, before starting
../.venv/bin/uvicorn sahay.main:app --port 8000                      # /v1/meta shows "postgres · redis"
SAHAY_TEST_PG_URL=$SAHAY_DATABASE_URL ../.venv/bin/pytest -q tests/test_storage.py
```

## Reset demo data
`rm -rf backend/var` (domain DB, traces and checkpoints are recreated and re-seeded on start).

## UI audit (Playwright)
`cd web && npx playwright test` starts the API and web dev server on 8000/3000 and runs every spec, including
`e2e/audit.spec.ts` (every button and link, sign up and log in, layout and axe checks). If a dev server already
holds those ports, `npx playwright test -c playwright.audit.config.ts` runs the same suite against a production
build on 3100/8100.
