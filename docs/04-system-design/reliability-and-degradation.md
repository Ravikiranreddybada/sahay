# Reliability and degradation levels

The API publishes a shared degradation level from 0 to 4. Consecutive observations are
required before a level changes; recovery takes more healthy samples than escalation.
When Redis is configured, replicas read and publish the same level under
`sahay:degradation:level`. Without Redis the controller is process-local.

| Level | Behavior |
|---|---|
| L0 | Normal provider routing. |
| L1 | Elevated latency or errors; retries and bulkheads remain bounded. |
| L2 | Degraded latency or error rate; dependency timeouts and offline fallback protect turns. |
| L3 | Severe provider errors; low-priority requests can be shed. |
| L4 | All provider breakers are open; the deterministic offline engine serves requests. Emergency triage remains deterministic. |

Operators can inspect the level in `/v1/meta` and scrape `sahay_degradation_level`.
The controller is policy-neutral: it changes service availability behavior, not clinical rules.

## Message delivery

**Outbound delivery is at-least-once, not exactly-once.** Every message is written to the
outbox before anything is sent. A worker leases one row, calls the provider, then marks the
row. A crash or a lost connection between the call and the mark means the same row is sent
again, so a member can receive a message twice.

| Rule | Behaviour |
|---|---|
| One reply per inbound message | The reply row is keyed by a hash of the inbound message id (`dedupe_key`). Processing the message again returns the first reply and does not run the turn again. |
| One row per reminder | Keyed `reminder:<reminder key>`. |
| Resend identity | Every resend carries the same outbox row id, in the `Idempotency-Key` header and in `biz_opaque_callback_data`. Meta does **not** deduplicate on either; the id only lets sends be correlated. |
| Send timeout | The provider call is cut off at 80% of `SAHAY_OUTBOX_LEASE_S` (default 30 s), so a send cannot outlive its lease. |
| Retry | Exponential backoff (2^attempts seconds, capped at 1 hour). |
| Dead state | After `SAHAY_OUTBOX_MAX_ATTEMPTS` (default 8) a row becomes `dead` and is never dispatched again. This also applies to rows whose worker kept dying. Counted in `sahay_outbox_dead_total`; listed at `GET /v1/channels/outbox/dead`. There is no automatic or API-driven requeue. |

**Inbound** messages (outside dev) are committed to `whatsapp_inbound_jobs` before the webhook
answers 200. A worker renews its lease while the turn runs. If the lease cannot be kept, only
that handler is cancelled, and the reply is fenced: a worker that no longer owns the message
writes nothing. A failed job retries and becomes `dead` after 5 attempts. Only the exception
type is stored.

A known gap: a reminder is claimed in `reminder_log` before its outbox row is written, so a
failure between the two loses that reminder instead of repeating it.

## Worker loops

`python -m sahay.channels.run_worker` runs these independently on Postgres. Each has its own
error handling and backoff (up to 60 s), counted in `sahay_worker_loop_errors_total{loop}`.

| Loop | Work |
|---|---|
| `inbound` | Claim and process one WhatsApp message |
| `outbound` | Dispatch one due outbox row |
| `reminders` | Vaccine sweep every `SAHAY_REMINDER_INTERVAL_S` (0 disables); a Postgres advisory lock lets one worker sweep at a time |
| `retention` | Every `SAHAY_RETENTION_INTERVAL_S`; does nothing unless the `retention` flag is on |
| `erasure` | Retry stores that failed during an erasure request |

SIGTERM stops the loops and releases an inbound job that is mid-processing. The worker uses
the same durable checkpointer as the API. Without Postgres (dev) it runs only the outbound
loop; the API process runs reminders, retention and erasure retries.
