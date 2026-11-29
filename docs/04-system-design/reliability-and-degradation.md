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
