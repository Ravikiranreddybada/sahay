# Scalability

## Today: the free demo

| Part | Runs on | Limit |
|---|---|---|
| Website | Vercel | Fine for a demo |
| API and agents | One Render instance, 512 MB | Sleeps when idle; first answer can take a minute |
| Data and checkpoints | Neon PostgreSQL | Free compute hours |
| Cache, locks, rate limits | Upstash Redis | Free request count |
| Model | Hosted Gemini, with an offline fallback | Provider rate limits |

Four organisations share one process. Each keeps a small search index in memory, built at start.

## Why it can grow

- The API keeps no conversation in memory. Checkpoints are in PostgreSQL, so any instance can continue a chat.
- Session, organisation and role travel in the signed token.
- Tools are behind the MCP hub. A server can move out of the process without a change to the graph.
- A slot is taken by one conditional update, so two people cannot book it.
- Rate limits and locks are in Redis and work across instances.

## What to change, and when

| Size | First thing that breaks | Change |
|---|---|---|
| 1–10 organisations | Code catalogue | Move the catalogue to tables and add staff accounts |
| 10–100 | Index memory and start time | Use the pgvector index (`rag/pg_index.py`) with an organisation filter |
| 100+ | Noisy neighbours | Limits and model budgets per organisation; separate worker pools |
| Large hospital groups | Data residency, audits | A database or cluster per customer; row-level security everywhere |
| 100,000 daily users | Model cost and rate limits | Tiered models and caching; see [capacity](../04-system-design/) |

## Not used, on purpose

Qdrant, Celery, Kubernetes, LiteLLM and NeMo Guardrails are not in the demo. They would not fit in 512 MB and
would add moving parts with no gain at this size. [ADR-0024](../05-decisions/ADR-0024-multi-tenant-platform.md)
gives the reason for each.

No load test has been run with the organisation features. The dated load results in
[load-testing.md](../04-system-design/load-testing.md) are from before them.
