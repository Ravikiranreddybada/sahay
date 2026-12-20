# Sahay — Grounded Care Assistant

Sahay helps families in India track medicines, lab results and vaccination schedules, and resolve care-service questions using member records and versioned policies. The architecture targets **100,000 daily active users**. The public demo uses sample data.

[Try the demo](https://sahay-web-nu.vercel.app/) · [Measured results](https://sahay-web-nu.vercel.app/metrics) · [GitHub](https://github.com/Ravikiranreddybada/sahay) · [API health](https://sahay-api-ki2z.onrender.com/healthz)

[![CI](https://github.com/Ravikiranreddybada/sahay/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Ravikiranreddybada/sahay/actions/workflows/ci.yml)

Open **Try the demo**, accept the notice, and ask for order `ORD-1042`. Then ask to cancel `ORD-1043` and decline the confirmation. Open **Health** to inspect the seeded family records. The demo has no staffed emergency handoff.

![Sahay sample UI at desktop width](docs/10-production-plan/browser-evidence/visual-1440.png)

```mermaid
flowchart LR
  Browser --> Web["Next.js · Vercel"] --> API["FastAPI · Render"]
  API --> Agent["LangGraph"]
  Simulator["WhatsApp simulator"] --> Agent
  Agent --> Tools["MCP hub · 5 domain servers / 23 tools"]
  Tools --> DB[("Neon PostgreSQL")]
  Agent --> DB
  Agent --> Redis[("Upstash Redis")]
  Agent --> KB["Versioned policies · hybrid RAG"]
  Agent --> Model["Hosted Gemini · offline fallback"]
```

[Agent state machine](docs/03-architecture/agent-graph.md) · [Read and write sequence, WhatsApp and CI](docs/03-architecture/architecture-overview.md) · [Proposed AWS topology](docs/04-system-design/deployment-aws.md)

| | |
|---|---|
| Agent runtime | LangGraph state machine, 11 nodes, bounded loops, `interrupt()` for write confirmation, durable checkpoints (Postgres or SQLite), per-thread turn lock (Redis across replicas) |
| Tools | 5 MCP servers, 23 tools, Streamable HTTP with service-token auth; hub injects session-derived `user_id` and scopes write idempotency keys per user |
| Retrieval | Structure-aware chunking, BM25 + dense + RRF, version gate (superseded *and* not-yet-effective SOPs never served), stale flags, atomic re-index |
| Context | Token-budgeted assembly (tool data > profile > memory > evidence), member profile per thread, pinned governing rules, cited ids |
| Safety | Deterministic emergency triage in English, Hinglish, Hindi, Telugu and Tamil (a match uses 0 LLM calls; an optional model check can only add urgency), PII redaction with Aadhaar/Luhn checksums (also in traces and outbox), **threat rule pack** (13 ATR-style rules, OWASP LLM Top 10, Hinglish + Devanagari, every example a test) → read-only mode; indirect-injection lines stripped from tool/KB data |
| Privacy | DPDP Act data rights: export (`GET /v1/me/data`) and erase conversation history (`DELETE /v1/me/history`, recent sign-in) across every member-keyed store; append-only audit of family-record access; retention job and disclaimer gate behind flags (off by default, on in the public demo); OTLP export uses structured metadata with free-text verifier diagnostics excluded |
| Grounding | Deterministic verifier against tool data + evidence only (never chat memory), as a 9-criterion **scorecard**: fake citations, invented numbers/ids, ignored live data, dosing language, claimed actions that never ran, "it's safe" verdicts, interactions not from the medicine database |
| Medicine reminders | Dose times the person sets (never read from a prescription), confirmed before saving, taken/skipped log, refill date; in-app only |
| Doctor brief link | Expiring, removable, audited; printable to PDF; no health data copied |
| Memory across chats | Only what the person saves, viewable and removable; never evidence, never read by emergency triage |
| FHIR R4 | Export of own records; import reviewed row by row before saving; no ABDM link |
| Family health records | Caregiver view of a parent's records under **scoped, expiring consent** (checked in the MCP server); brands → molecules incl. combination products; same molecule from two prescribers; recorded interactions with source (**the database decides, the model explains**); lab trends across labs and units with the conversion cited; visit brief with the questions worth asking |
| Auth | Signed session tokens; user identity never from the request body; `ops` role for traces, handoffs, KB, evals, channels (read-only `viewer` on the public demo); revocable sessions |
| Reliability | Model tiers, retries, circuit breaker, fallback model, **offline-engine degradation** on full outage, crash → handoff (never a 500), Redis limiter + semantic cache keyed by prompt+KB version |
| Channels | WhatsApp Cloud API webhook (signature check, retry dedupe, verified number linking, single-use confirmation codes on Yes/No) over the same agent; at-least-once delivery with a dead state; vaccine reminders 7 days / 1 day before each dose, queued once per dose |
| Evals | 78 golden + 24 held-out end-to-end cases + **counterfactual invariance** suite (141 runs: gender, age, name, locality, language must not change the decision), offline CI thresholds for emergency recall, write confirmation, cross-user leak rate and counterfactual consistency |
| Observability | Own span store + **OTLP/JSON export with OpenTelemetry GenAI conventions** (`invoke_agent`, `chat`, `execute_tool`) to any collector, privacy allow-list |
| UI | Next.js: installable, with emergency numbers when offline; chat with live node stream + confirm cards + grounding scorecard + voice input (en-IN / hi-IN), **Health tab** (family switcher, molecule chips, flags, lab sparklines with reference band, visit brief, data rights), WhatsApp simulator + reminders + outbox, trace waterfall, eval dashboard (golden / held-out / counterfactual), KB freshness + handoff queue |

## Run locally

Use **Python 3.12** and **Node.js 22**. Start these commands from the repository root. The offline sample flow needs no provider keys, PostgreSQL, Redis, or Neon Auth.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r backend/requirements.lock
.venv/bin/pip install --no-deps -e backend
cd backend
SAHAY_ENV=dev SAHAY_DEV_LOGIN=true SAHAY_LLM_PROVIDER=offline SAHAY_DATABASE_URL= SAHAY_REDIS_URL= ../.venv/bin/uvicorn sahay.main:app --port 8000
```

From the repository root in a second terminal:

```bash
cd web
npm ci
NEXT_PUBLIC_DEMO_AUTH=true BACKEND_URL=http://127.0.0.1:8000 npm run dev
```

Open [localhost:3000/app](http://localhost:3000/app). The API reports readiness at [localhost:8000/readyz](http://localhost:8000/readyz). The dev login flag is for local development. See the [local runbook](docs/08-build-plan/runbook-local-dev.md) for tests, Compose, PostgreSQL and Redis integration variables, and optional hosted providers.

## Evidence and deployment scope

| Area | Evidence |
|---|---|
| Offline evals | 78/78 golden and 24/24 held-out cases passed, with agreement across 141 variants in 15 counterfactual scenarios. Cases are project-authored. [Method and limits](docs/06-evals/eval-strategy.md) |
| Gemini evals | December 17 baseline recorded 62/78 golden cases, below gate tolerances, and 21/24 held-out. The counterfactual run completed 73/141 variants before quota exhaustion. [Provider results](docs/06-evals/eval-strategy.md#gemini-flash-lite-baseline-2026-12-17) |
| Tests and CI | The linked Actions runs give current status, executed steps, test totals and skips. Provider-backed CI needs a configured credential. |
| Scale and cost | 100,000 DAU is a [capacity target](docs/04-system-design/capacity-estimation.md). ₹2.3 per four-turn conversation is [modeled](docs/04-system-design/cost-model.md). The separate live Gemini sample estimated about ₹0.65 at list prices from 10 completed turns. |
| Channels | The live demo exercises the WhatsApp simulator. Real delivery requires Meta credentials, a registered number and an approved proactive-message template. |
| Infrastructure | The repository contains Docker Compose and AWS Terraform configuration. CI validates the Terraform. AWS resources have never been provisioned with it. |
| Medicine data | A small curated interaction set with sources supports demo flows. Clinical use requires a licensed source and independent validation. |
| Debugging | [Incident log](docs/07-debugging/incident-log.md) with 32 numbered entries covering development, audit and live demo findings. |

## Docs

[Documentation index](docs/README.md) · [Contribution guide](CONTRIBUTING.md) · [Resume examples](docs/09-interview/resume-bullets.md)

## Layout
```
backend/sahay/   agent/ (graph, nodes, verifier, prompts)  llm/ (router, adapters, offline engine, structured)  health/ (catalog, labs)
                 mcp_servers/ (servers, hub, store)  channels/ (whatsapp, reminders, outbox)  rag/  context/
                 safety/ (+ rules/threat_rules.yaml)  obs/ (+ otel.py)  reliability/ (breaker, cache, limiter, redis)  store/  auth.py  main.py
backend/data/kb/ versioned SOPs     backend/evals/ golden + held-out + counterfactual + runner     backend/tests/
web/             Next.js app        infra/terraform/   docker-compose.yml   .github/workflows/ci.yml   docs/
```
