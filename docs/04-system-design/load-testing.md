# Load Testing

Scripts: [`backend/loadtest/k6.js`](../../backend/loadtest/k6.js), [`backend/loadtest/locustfile.py`](../../backend/loadtest/locustfile.py).

## Plan
| Test | Shape | Pass criteria |
|---|---|---|
| Smoke | 5 VUs, 2 min | 0 errors |
| Baseline | ramp to 50 turns/s, hold 15 min | p95 ≤ 4 s, error < 0.5 %, no pod > 80 % in-flight |
| Burst | 50 → 150 turns/s in 60 s, hold 5 min | autoscale within 3 min; shed (503) < 2 %; no 5xx from crashes |
| Soak | 30 turns/s, 4 h | no memory growth; checkpoint write latency flat |
| Provider brownout | inject 30 % LLM timeouts (fault flag) | fallback rate ↑, breaker opens, p95 ≤ 8 s, no retry storm |
| MCP outage | kill `mcp-claims` | claim turns degrade to KB + ticket; other intents unaffected |

Run locally (offline engine, measures *our* overhead, not the provider's):
```bash
k6 run -e BASE=http://localhost:8000 backend/loadtest/k6.js
```
Mix used: 35 % order/lab/claim status, 25 % policy FAQ, 15 % journeys, 10 % booking, 10 % follow-ups, 5 % safety cases.

## Results (2026-12-11, offline engine)
So these measure **our own overhead only**: a real model adds seconds per turn and its own rate limits.
One 32-core machine that also ran the load generator (`grafana/k6` in Docker) and other work (load average about 10).
60 s at each steady rate (`-e HOLD=60s`), per-user and per-IP limits lifted, no Redis.

| Setup | Offered turns/s | Served turns/s | p50 | p95 | p99 | HTTP errors |
|---|---|---|---|---|---|---|
| 1 process, SQLite | 10 | 10 | 35 ms | 44 ms | 48 ms | 0 |
| 1 process, SQLite | 25 | 25 | 27 ms | 39 ms | 80 ms | 0 |
| 1 process, SQLite | 50 | 48 | 2.75 s | 10.6 s | 15.4 s | 0 |
| 4 workers, Postgres | 50 | 50 | 42 ms | 119 ms | 233 ms | 0 |
| 4 workers, Postgres | 150 | 129 | 3.6 s | 15.1 s | 24.9 s | 0 (1 turn answered with the failure fallback) |

The 50 turns/s baseline rate is met by 4 workers; the 150 turns/s burst is not. **Not run:** the 15-minute baseline,
soak, brownout, MCP outage, several hosts, autoscaling.
