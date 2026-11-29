# Observability and service objectives

The Prometheus-compatible metrics are defined in `backend/sahay/obs/metrics.py`.
The dashboard and alert rules in `infra/observability/` provide the deployment
templates for request rate, turn latency, in-flight load, and emergency response.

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
