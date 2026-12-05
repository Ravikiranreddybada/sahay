# Observability and service objectives

The Prometheus-compatible metrics are defined in `backend/sahay/obs/metrics.py`.
The dashboard and alert rules in `infra/observability/` provide the deployment
templates for request rate, turn latency, in-flight load, and emergency response.

Delivery and worker metrics: `sahay_outbox_dead_total` (messages that exhausted their
attempts) and `sahay_worker_loop_errors_total{loop}`. The worker process serves them only when
`SAHAY_WORKER_METRICS_PORT` is set (0 = off). No alert rule or scrape target for them has been
added yet.

## Objectives

- Availability: 99.9% successful non-emergency chat turns over 30 days.
- Latency: general p99 turn latency below 8 seconds; emergency detect-to-response
  p99 below 3 seconds.
- Error budget burn: fast window 1 hour / 5 minutes and slow window 6 hours / 30
  minutes are represented in `infra/observability/alerts.yml`.
- Each alert links to the matching runbook in
  `docs/07-debugging/failure-mode-playbook.md`.

The files are deployment configuration only. Paging, scrape connectivity, metric
label cardinality, and actual SLO attainment have not been verified at runtime.

Conversation cost is available per trace at `/v1/traces/{trace_id}/cost`. It sums recorded
input/output token counts using `models.yaml` prices and reports cache hits as zero incremental
cost; it is an estimate, not a provider billing record. De-identified event export is local and
disabled by default (`SAHAY_EVENT_EXPORT_ENABLED=false`).
