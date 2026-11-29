# Phase A — Backend core

Rules: [agent-protocol.md](agent-protocol.md). Status: [tracker.md](tracker.md). All paths are under `backend/` unless noted.
Check the code before building; an item may be partly there.

## A1 — Finish the async data layer
The pool (`store/pool.py`) and the traces, handoff and inbound stores already use it.

| ID | Build | Files |
|---|---|---|
| P0-D5 | Move the outbox store and worker onto the async pool. Keep `FOR UPDATE SKIP LOCKED`, lease and backoff behaviour. | `sahay/channels/outbox.py`, `channels/worker.py` |
| P0-D6 | Move the MCP domain store (`_PostgresConnection`) onto the pool. | `sahay/mcp_servers/store.py` |
| P0-D7 | Remove the per-store `threading.Lock` and single connections; `/readyz` uses the pool. `psycopg.connect(` may stay only in the migration helper. SQLite paths may keep what they need. | the stores above, `api/` |

## A2 — Outbox and worker reliability
| ID | Build | Files |
|---|---|---|
| R-4 | Wrap the provider send in `asyncio.wait_for(…, 0.8 * lease_s)`; on timeout schedule a retry. Send the outbox row id as the provider idempotency key where supported. | `channels/worker.py`, `channels/whatsapp.py` |
| R-5 | After `max_attempts` (setting, default 8) a row becomes `dead`. Ops-only list of dead rows, `outbox_dead_total` metric. Migration `017` if the schema needs it. | `channels/outbox.py`, `obs/metrics.py` |
| R-6 | A lost inbound lease cancels the running handler, not the worker process. Check the lease before sending. | `channels/run_worker.py` |
| P23-R1 | Run inbound, outbound and reminder sweep as separate tasks with their own error handling and backoff. Make the sweep non-blocking. | `channels/run_worker.py`, `channels/reminders.py` |
| P23-R2 | Write the reply keyed by inbound message id, so a re-run does not send a second reply. | `channels/inbound_jobs.py`, `outbox.py` |
| P23-R3 | Reuse the same idempotency key on resend; document at-least-once delivery in `docs/04-system-design/reliability-and-degradation.md`. | `channels/outbox.py` |

## A3 — Privacy and consent
| ID | Build | Files |
|---|---|---|
| P23-SE6 | Small feature-flag module (env or Redis backed, default off). Used by D-7. | new `sahay/flags.py` |
| D-7 | Batched retention job, off by default, days per table from settings (defaults in `human-decisions.md` H-3). | new `store/retention.py`, `config.py` |
| S-2 | One erase/export registry over every user-keyed store; per-store result returned, failures retried; threads found from the checkpoint store; erasure needs a recent re-auth. | new `store/erasure.py`, the stores, `api/` |
| S-3 | Append-only access audit of family-record reads and denials; no health values; pseudonymise on erasure. Migration `013`. | new `store/access_audit.py`, `mcp_servers/servers.py` |
| S-4 | Consent grant and revoke: OTP to the member's phone, receipt, audit rows. Provider interface with a local fake sender. Migration `014`. | `api/`, `mcp_servers/servers.py` |
| S-17 | Store the account holder's disclaimer acceptance (versioned by wording hash) and gate chat on it, behind a flag that is off until wording is chosen. Migration `018`. | new `safety/consent.py` |

## A4 — Safety, security, API
| ID | Build | Files |
|---|---|---|
| P0-E | `interaction_coverage` = known interaction / known none / **unknown**. Unknown says "ask your pharmacist or doctor"; the verifier rejects a "safe" claim; Health tab shows it. Pluggable `InteractionSource`; connect the unused `health/drug_catalog.py` interface. | `health/catalog.py`, `agent/verify.py`, `mcp_servers/servers.py`, `web/` |
| M-3 | Pin sampling per call kind from settings (`temperature=0` for classify, plan and repair; low for answers) in every adapter, including `vllm_adapter.py`. | `llm/`, `config.py` |
| S-9 | Per-IP limit on unauthenticated routes; trust forwarded headers only from a configured proxy range; add the WAF rate rule in Terraform if it is missing. | `api/`, `Dockerfile`, `config.py` |
| P23-S3 | First WhatsApp link needs an OTP; a write confirmed over WhatsApp needs a fresh nonce or a web confirm link. | `channels/` |
| P23-SE4 | Keyset cursor on the trace, handoff and outbox list endpoints (traces may already have it). | `api/`, stores |
