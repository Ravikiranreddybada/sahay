# Sahay

### A multi-tenant, agentic healthcare platform

One LangGraph engine runs a different assistant for a hospital, a clinic, a diagnostic centre and an insurer. Each has its own agents, documents, doctors and console. Sahay reads records and approved documents before it answers, shows its sources, and pauses before it changes anything. The original family care app is still at `/app`.

[![CI](https://github.com/Ravikiranreddybada/sahay/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Ravikiranreddybada/sahay/actions/workflows/ci.yml)

**[Open the public demo](https://sahay-web-nu.vercel.app/)** · **[Explore measured results](https://sahay-web-nu.vercel.app/metrics)** · [Browse the docs](docs/README.md) · [Check API health](https://sahay-api-ki2z.onrender.com/healthz)

> [!NOTE]
> The four organisations are invented. The public demo uses sample data and a WhatsApp simulator. It has no staffed emergency handoff. The AWS deployment described in this repository is a design, not a running production environment.

## See it in two minutes

1. Open the [live demo](https://sahay-web-nu.vercel.app/demo). There is no login; accept the notice.
2. At Sunrise Hospital, ask **“Find a cardiologist”**, choose a time, and confirm.
3. Change to Harborline Health Cover and ask **“Show my claims”**. The hospital booking is not there.
4. In the [console](https://sahay-web-nu.vercel.app/console), change the colour or switch an agent off, then ask again.
5. Open the [family app](https://sahay-web-nu.vercel.app/app) for medicines, lab trends and reminders.

How it works: [platform documents](docs/11-platform/README.md) · [what works and what is planned](docs/11-platform/feature-status.md)

![Sahay demo at desktop width](docs/10-production-plan/browser-evidence/visual-1440.png)

## How a question travels

```mermaid
flowchart TD
    Person([Person]) --> Web[Next.js web app]
    Web -->|HTTPS + event stream| API[FastAPI]
    API -->|signed session identity| Guard[Safety and privacy guard]
    Guard -->|emergency match| Emergency[Deterministic guidance]
    Guard -->|ordinary request| Graph[LangGraph agent]
    Graph -->|member-scoped reads| Tools[MCP domain tools]
    Graph -->|current policy| RAG[Hybrid retrieval]
    Tools --> Evidence[Record + policy evidence]
    RAG --> Evidence
    Evidence --> Answer[Draft answer]
    Answer --> Verify[Grounding verifier]
    Verify -->|grounded response| Response[Stream response to person]
    Emergency --> Response
    Graph -->|proposed write| Confirm{Person confirms?}
    Confirm -->|yes, once| Tools
    Confirm -->|no| Response
```

**The key boundary:** emergency rules run without a model; writes pause for confirmation; a final answer is checked against tool results and retrieved evidence. The full [agent graph](docs/03-architecture/agent-graph.md) documents the other exits, retries and handoffs.

## What runs where

```mermaid
flowchart LR
    subgraph Demo[Public demo]
        Browser[Browser] --> Vercel[Next.js on Vercel]
        Vercel --> Render[FastAPI on Render]
        Render --> Agent[LangGraph]
        Agent --> Hub[MCP hub · five domain servers]
        Hub --> Neon[(Neon PostgreSQL)]
        Agent --> Policy[Versioned policies + hybrid retrieval]
        Agent --> Gemini[Hosted Gemini / offline fallback]
        Render --> Upstash[(Upstash Redis)]
    end
    Simulator[WhatsApp simulator] --> Render
```

The MCP servers cover **orders, care services, claims, care journeys and health records**. The API derives `user_id` from the signed session; the hub injects it into tool calls, and health-record access checks scoped, expiring consent. Redis supports shared rate limits, locks and cache; PostgreSQL stores domain records and resumable checkpoints.

**[Explore the interactive Archify map](docs/03-architecture/sahay-demo.html)** for component links to source files. The [architecture overview](docs/03-architecture/architecture-overview.md) expands the confirmation, WhatsApp, CI and consent flows. The [proposed AWS topology](docs/04-system-design/deployment-aws.md) is documented separately from the running demo.

## Capabilities and guardrails

| Area | What is implemented |
|:---|:---|
| **Care and records** | Family health records, lab trends with unit conversions, medicine brand-to-molecule resolution, recorded interactions with sources, vaccination and surgery journeys, and a printable visit brief. Medicine safety comes from the database; unknown coverage is never called safe. |
| **Actions** | Order and care-service tools use member-scoped identity. Changes require a confirmation card and an idempotency key. A declined action is not sent. |
| **Grounded answers** | Versioned policy retrieval combines BM25 and vectors. The verifier checks claims, citations, numbers, dosing language and reported actions against retrieved evidence and live tool data. |
| **Safety** | Deterministic emergency triage supports English, Hinglish, Hindi, Telugu and Tamil. Prompt-injection rules can force read-only mode; untrusted tool and policy text is filtered. |
| **Privacy** | Signed sessions, expiring caregiver consent, access audits, export and history erasure, and a telemetry allow-list that excludes health text from external traces. |
| **Everyday use** | Confirmed in-app medicine reminders, saved notes across chats, voice input, installable web UI, photo-to-record review, FHIR R4 export and reviewed import, and an expiring doctor-brief link. |
| **Operations** | Streaming node progress, trace waterfall, eval dashboard, KB freshness, handoff queue, WhatsApp simulator, outbox and delivery worker. |

The [safety design](docs/03-architecture/safety-and-guardrails.md), [MCP layer](docs/03-architecture/mcp-layer.md), [retrieval pipeline](docs/03-architecture/rag-pipeline.md) and [API reference](docs/03-architecture/api-reference.md) contain the implementation details.

## Run it locally

Use **Python 3.12** and **Node.js 22**. The offline sample flow needs no provider keys, PostgreSQL, Redis or Neon Auth.

**Terminal 1 — API** (start at the repository root):

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r backend/requirements.lock
.venv/bin/pip install --no-deps -e backend
cd backend
SAHAY_ENV=dev SAHAY_DEV_LOGIN=true SAHAY_LLM_PROVIDER=offline SAHAY_DATABASE_URL= SAHAY_REDIS_URL= ../.venv/bin/uvicorn sahay.main:app --port 8000
```

**Terminal 2 — web** (start at the repository root):

```bash
cd web
npm ci
NEXT_PUBLIC_DEMO_AUTH=true BACKEND_URL=http://127.0.0.1:8000 npm run dev
```

Open [localhost:3000/app](http://localhost:3000/app). Check API readiness at [localhost:8000/readyz](http://localhost:8000/readyz). `SAHAY_DEV_LOGIN=true` is for local development. The [local runbook](docs/08-build-plan/runbook-local-dev.md) covers tests, Compose and optional hosted services.

### See the hospital side

`./scripts/showcase.sh` starts a made-up hospital on your computer: hospital records, Slack, Gmail, Calendar, e-mail, webhooks and the website chat.
The Sahay code is real; the outside services and all data are stand-ins. Read [the showcase guide](docs/11-platform/showcase.md).

## Evidence, targets and limits

| Topic | What the evidence says |
|:---|:---|
| **Offline evals** | 78/78 project-authored golden and 24/24 held-out cases passed; 141 counterfactual variants agreed across 15 scenarios. See the [method and limits](docs/06-evals/eval-strategy.md). |
| **Hosted model** | The December 17 Gemini baseline recorded 62/78 golden and 21/24 held-out cases. Its counterfactual run stopped at 73/141 variants when quota ran out. See [provider results](docs/06-evals/eval-strategy.md#gemini-flash-lite-baseline-2026-12-17). |
| **Scale and cost** | 100,000 daily active users is a [capacity target](docs/04-system-design/capacity-estimation.md). ₹2.3 per four-turn conversation is [modeled](docs/04-system-design/cost-model.md); a separate 10-turn live sample estimated about ₹0.65 at list prices. |
| **Clinical scope** | The medicine interaction set is small and curated for demo flows. Clinical use needs a licensed source and independent validation. |
| **External services** | The demo uses a WhatsApp simulator. Real WhatsApp delivery needs Meta credentials, a registered number and an approved template. AWS Terraform exists, but its resources have not been provisioned. |
| **Current checks** | [GitHub Actions](https://github.com/Ravikiranreddybada/sahay/actions/workflows/ci.yml) is the source for current CI status, test totals and skips. The [incident log](docs/07-debugging/incident-log.md) records development and demo findings. |

## Find your way around

| Path | Purpose |
|:---|:---|
| [`backend/sahay/`](backend/sahay/) | FastAPI, agent graph, MCP servers, retrieval, safety, health records, channels and storage |
| [`backend/evals/`](backend/evals/) · [`backend/tests/`](backend/tests/) | Eval cases and test suite |
| [`web/`](web/) | Next.js app, health views, simulator and operations UI |
| [`infra/terraform/`](infra/terraform/) · [`.github/workflows/`](.github/workflows/) | Proposed infrastructure and automation |
| [`docs/`](docs/README.md) | Architecture, decisions, system design, evals, runbooks and debugging |
| [`docs/10-production-plan/`](docs/10-production-plan/README.md) | Build plan, status tracker and remaining blocked work |

[Contribution guide](CONTRIBUTING.md) · [Architecture decisions](docs/05-decisions/README.md) · [Demo and interview guide](docs/09-interview/)
