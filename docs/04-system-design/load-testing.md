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

## Results for many clients (2026-12-24, G-21)
Script: [`backend/loadtest/clients.py`](../../backend/loadtest/clients.py). One 8-core Mac ran everything: the API with 4 workers, PostgreSQL 16 with the
row lock on, Redis 7 and the load generator. 20 normal clients, each with its own (made-up) hospital system that answers in 80 ms.
Fixed rates for 11 s a phase: normal clients 10 turns/s together, the noisy client 40/s, the client with a dead system 4/s.
Offline engine: no AI provider is in these times. A small and short test: it shows that clients do not disturb each other, **not** the capacity.

| Phase | Who | Turns sent | p50 | p95 | p99 | What they got |
|---|---|---|---|---|---|---|
| normal only | normal clients | 110 | 147 ms | 234 ms | 255 ms | answered 110 |
| + one noisy | normal clients | 110 | 130 ms | 211 ms | 228 ms | answered 110 |
| + one noisy | noisy client | 440 | 127 ms | 215 ms | 303 ms | told to wait 379, answered 61 |
| + one noisy | its emergency messages | 5 | 26 ms | 41 ms | 41 ms | emergency advice 5 |
| + one dead system | normal clients | 110 | 136 ms | 181 ms | 214 ms | answered 110 |
| + one dead system | client with the dead system | 44 | 8.0 s | 8.1 s | 8.1 s | "system did not answer" 26, "slow to respond" 2, told to wait 7, answered 9 (questions that need no record) |
| + both | normal clients | 110 | 123 ms | 207 ms | 217 ms | answered 110 |
| + both | noisy client | 440 | 126 ms | 236 ms | 299 ms | told to wait 380, answered 60 |
| + both | client with the dead system | 44 | 38 ms | 94 ms | 8.1 s | "system did not answer" 36, answered 8 |

The test found two faults, now fixed. Before them the client with the dead system waited up to 31.6 s:
- people who asked the same personal question waited in one line, because the answer cache let one question through at a time;
- the wait for a free call place was outside the time limit, and one client could take all of the shared places.

**Not run for many clients:** real AI providers, real hospital systems, more than one host, a long soak, more than 22 clients, the burst rate.
