# Sahay — Grounded Care Assistant

An agentic healthcare **care assistant** that is *reliably right instead of confidently wrong*: query
resolution for orders, lab reports, claims and refunds, plus personalised **vaccination** and **surgery**
journeys. LangGraph + MCP + hybrid RAG + eval gate. Designed for **1 lakh daily active users**.

```mermaid
flowchart LR
  subgraph Clients
    web["Web app (Next.js)"]
    wa["WhatsApp webhook"]
    ext["Outside assistant<br/>(MCP client)"]
  end
  subgraph API["API (FastAPI)"]
    agent
    gw["Read-only MCP gateway<br/>OAuth 2.1 + PKCE"]
  end
  subgraph agent["Agent (LangGraph)"]
    direction TB
    guard["Input rules"] --> triage{"Emergency?"}
    triage -- yes --> e112["Fixed 112 message<br/>+ urgent handoff, no model"]
    triage -- no --> plan["Plan and call tools"]
    plan --> confirm["Person confirms<br/>any write"]
    confirm --> plan
    plan --> rag["Retrieve policy text"] --> answer["Model answers"] --> verify["Rules check it<br/>against the data"]
  end
  web --> guard
  wa --> guard
  ext --> gw
  plan --> hub["Tool hub: adds the user's id"]
  gw -- "read tools only" --> hub
  hub --> mcp["5 MCP servers"] --> db[("Postgres or SQLite")]
  answer -.-> llm["Gemini, Claude, a local model,<br/>or the offline engine"]
```

| | |
|---|---|
| Agent runtime | LangGraph state machine, 11 nodes, bounded loops, `interrupt()` for write confirmation, durable checkpoints (Postgres or SQLite), per-thread turn lock (Redis across replicas) |
| Tools | 5 MCP servers, 22 tools, Streamable HTTP with service-token auth; hub injects `user_id` + per-user idempotency keys (no IDOR, no double booking, no cross-user replay) |
| Retrieval | Structure-aware chunking, BM25 + dense + RRF, version gate (superseded *and* not-yet-effective SOPs never served), stale flags, atomic re-index |
| Context | Token-budgeted assembly (tool data > profile > memory > evidence), member profile per thread, pinned governing rules, cited ids |
| Safety | Deterministic emergency triage in English, Hinglish, Hindi, Telugu and Tamil (a match uses 0 LLM calls; an optional model check can only add urgency), PII redaction with Aadhaar/Luhn checksums (also in traces and outbox), **threat rule pack** (13 ATR-style rules, OWASP LLM Top 10, Hinglish + Devanagari, every example a test) → read-only mode; indirect-injection lines stripped from tool/KB data |
| Privacy | DPDP Act data rights: export (`GET /v1/me/data`) and erase conversation history (`DELETE /v1/me/history`, recent sign-in) across every member-keyed store; append-only audit of family-record access; retention job and disclaimer gate behind flags (off by default, on in the public demo); OTLP export ships no health data |
| Grounding | Deterministic verifier against tool data + evidence only (never chat memory), as a 9-criterion **scorecard**: fake citations, invented numbers/ids, ignored live data, dosing language, claimed actions that never ran, "it's safe" verdicts, interactions not from the medicine database |
| Medicine reminders | Dose times the person sets (never read from a prescription), confirmed before saving, taken/skipped log, refill date; in-app only |
| Doctor brief link | Expiring, removable, audited; printable to PDF; no health data copied |
| Memory across chats | Only what the person saves, viewable and removable; never evidence, never read by emergency triage |
| FHIR R4 | Export of own records; import reviewed row by row before saving; no ABDM link |
| Family health records | Caregiver view of a parent's records under **scoped, expiring consent** (checked in the MCP server); brands → molecules incl. combination products; same molecule from two prescribers; recorded interactions with source (**the database decides, the model explains**); lab trends across labs and units with the conversion cited; visit brief with the questions worth asking |
| Auth | Signed session tokens; user identity never from the request body; `ops` role for traces, handoffs, KB, evals, channels (read-only `viewer` on the public demo); revocable sessions |
| Reliability | Model tiers, retries, circuit breaker, fallback model, **offline-engine degradation** on full outage, crash → handoff (never a 500), Redis limiter + semantic cache keyed by prompt+KB version |
| Channels | WhatsApp Cloud API webhook (signature check, retry dedupe, verified number linking, single-use confirmation codes on Yes/No) over the same agent; at-least-once delivery with a dead state; vaccine reminders 7 days / 1 day before each dose, queued once per dose |
| Evals | 78 golden + 24 held-out end-to-end cases + **counterfactual invariance** suite (141 runs: gender, age, name, locality, language must not change the decision), hard gates (emergency recall, write confirmation, cross-user leak, counterfactual consistency), CI gate |
| Observability | Own span store + **OTLP/JSON export with OpenTelemetry GenAI conventions** (`invoke_agent`, `chat`, `execute_tool`) to any collector, privacy allow-list |
| UI | Next.js: installable, with emergency numbers when offline; chat with live node stream + confirm cards + grounding scorecard + voice input (en-IN / hi-IN), **Health tab** (family switcher, molecule chips, flags, lab sparklines with reference band, visit brief, data rights), WhatsApp simulator + reminders + outbox, trace waterfall, eval dashboard (golden / held-out / counterfactual), KB freshness + handoff queue |

## Run it
```bash
python3 -m venv .venv && .venv/bin/pip install -e "backend[dev]"
cd backend && ../.venv/bin/uvicorn sahay.main:app --port 8000      # API (offline engine if no key)
cd web && npm install && npm run dev                              # landing http://localhost:3000 · app http://localhost:3000/app
cd backend && ../.venv/bin/pytest -q && ../.venv/bin/python -m evals.run_evals
docker compose up --build                                         # full stack: Postgres, Redis, remote MCP server
```
Set `GEMINI_API_KEY` to use Gemini (3.5 Flash-Lite default tier), or
`ANTHROPIC_API_KEY` to use Claude. With `SAHAY_LLM_PROVIDER=auto` (the default), Gemini takes
precedence when both keys are set. Without either key, the deterministic offline engine runs
everything — it is also the production degradation mode (ADR-0015).
To use a self-hosted model, set `SAHAY_LLM_PROVIDER=vllm`, `SAHAY_LOCAL_LLM_ENDPOINT` and
`SAHAY_LOCAL_LLM_MODEL` (any OpenAI-compatible server with tool calling).

## Status (honest)
Current work follows the build-only [work plan](docs/10-production-plan/README.md): items marked `BUILT` there are written
and wired, not necessarily tested. The table below predates that plan and was not re-checked on 2026-11-29.

| Area | State |
|---|---|
| Backend, graph, MCP, RAG, safety, auth, channels, evals, web build | ✅ built; 471 tests passed and 9 skipped on 2026-12-11 without a Postgres server (Redis via fakeredis+Lua, remote MCP over HTTP) |
| Golden 78/78, held-out 24/24, counterfactual 15/15 (141 runs) | ✅ offline engine — gates proven to fail when triage is broken or biased on purpose; caveats in [docs/06-evals/eval-strategy.md](docs/06-evals/eval-strategy.md) |
| Medicine interaction table | ⚠️ small curated demo set with sources; not a clinical reference (production: licensed DDI source behind the same call, ADR-0018) |
| Browser tests | ✅ 24 passed, 14 skipped for this stack (2026-12-11): chat, health records, consent, feedback review, connecting an outside app |
| Outside MCP clients | ✅ read-only gateway; tried with the MCP SDK's own client. Not yet tried from Claude Desktop |
| Red team | ⚠️ 40 attacks we wrote: rules only 40/40, local Qwen3-8B 35/40; Gemini not attacked. [Report](docs/06-evals/red-team.md) |
| Docker compose (API ×2 workers, Postgres, Redis, remote MCP, web) | ✅ built and run end-to-end; first run found a migration race (fixed) |
| Terraform | ✅ `init` + `validate` + `fmt` pass; never `apply`-ed (no AWS account used) |
| Real-model eval numbers | Local Qwen3-8B only: golden 50 % pass, gate failed; emergency recall 100 %. Demo model (Gemini) not measured. [Details](docs/06-evals/eval-strategy.md) |
| WhatsApp to a real number | ⏳ needs a Meta app, number and token; today replies go to the outbox as `simulated` |
| Traces / handoffs / outbox in Postgres | 🧭 still SQLite files; checkpoints, cache, limiter and locks have prod backends |

v0.3 (October 2026, from a sweep of trending GitHub repos — see [research](docs/01-research/github-repo-research.md#october-2026-sweep--trending-repos-and-what-v03-took)) added family health records, the verifier scorecard, the threat rule pack, the counterfactual gate, OTLP export and DPDP data rights, and found INC-017…019 on the way.

The October 2026 audit (INC-009…016 in [docs/07-debugging/incident-log.md](docs/07-debugging/incident-log.md)) found and fixed: emergency phrasings that were missed, a cross-user idempotency replay, a wrong-child vaccine answer, raw PII in traces, no API auth, crashes on LLM outage, lost messages under concurrent turns, and a verifier that trusted numbers from chat memory.

## Docs
Measured quality, speed and cost, each dated and sourced: the live site's `/metrics` page.

Start at [docs/README.md](docs/README.md): research (what we took from 30+ repos), tech stack, architecture,
**system design for 1 lakh users** (capacity math, scaling, caching, degradation ladder, cost model ₹2.3/conversation),
23 ADRs, eval strategy, failure-mode playbook + 32 logged incidents, build guide, interview kit.

## Layout
```
backend/sahay/   agent/ (graph, nodes, verifier, prompts)  llm/ (router, adapters, offline engine, structured)  health/ (catalog, labs)
                 mcp_servers/ (servers, hub, store)  channels/ (whatsapp, reminders, outbox)  rag/  context/
                 safety/ (+ rules/threat_rules.yaml)  obs/ (+ otel.py)  reliability/ (breaker, cache, limiter, redis)  store/  auth.py  main.py
backend/data/kb/ versioned SOPs     backend/evals/ golden + held-out + counterfactual + runner     backend/tests/
web/             Next.js app        infra/terraform/   docker-compose.yml   .github/workflows/ci.yml   docs/
```
