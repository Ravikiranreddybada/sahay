# Architecture Overview

## Public demo

[Open the interactive architecture map](sahay-demo.html) to follow a chat request through the web app, API, agent, and domain tools. Select a component’s source badge to open its code or deployment documentation at the mapped revision.

## Proposed AWS topology

```mermaid
flowchart LR
  subgraph Client
    W[Next.js web app<br/>chat + trace inspector + evals]
  end
  subgraph Edge
    CF[CloudFront + WAF] --> ALB[ALB]
  end
  W --> CF
  ALB --> API

  subgraph API["API service (FastAPI, N replicas)"]
    RL[Rate limiter<br/>token bucket] --> G[LangGraph runtime]
    G --> MR[Model router<br/>tiers, retries, breaker, fallback]
    G --> HUB[MCP hub<br/>scoping, authz, idempotency, timeouts]
    G --> RET[Hybrid retriever<br/>BM25 + vectors + RRF]
    G --> SC[Semantic cache]
    G --> TR[Tracer]
  end

  MR --> LLM1[(Claude API)]
  MR --> LLM2[(Bedrock: fallback capacity)]
  HUB --> M1[MCP: orders]
  HUB --> M2[MCP: care_services]
  HUB --> M3[MCP: claims]
  HUB --> M4[MCP: care_journeys]
  HUB --> M5[MCP: health]
  M1 & M2 & M3 & M4 & M5 --> DS[(Domain services / DBs)]

  G <--> CP[(Aurora PG<br/>checkpoints)]
  SC <--> R[(Redis)]
  RL <--> R
  RET <--> PGV[(pgvector)]
  TR --> K[Kinesis] --> S3[(S3 traces)]
  TR --> LF[Langfuse/Phoenix OTLP]

  subgraph Async
    Q[SQS] --> WK[Worker: ingest, re-embed, evals, reminders]
  end
  WK --> PGV
  EB[EventBridge Scheduler] --> Q
```

## Request lifecycle (one turn)
1. **Edge**: WAF (bot/abuse rules) → ALB → API replica (stateless).
2. **Auth + rate limit**: user id from session/JWT; per-user token bucket (Redis Lua).
3. **Graph run** (`thread_id` → checkpoint loaded from Postgres):
   `guard_in → classify → [plan_tools ⇄ execute | confirm] → retrieve → answer → verify → finalize`
4. **Streaming**: every node completion is pushed to the client as an SSE event (UI shows progress).
5. **Persistence**: new checkpoint written; trace flushed async; metrics incremented.
6. **HITL**: a write tool pauses the graph with `interrupt()`; the client gets a confirm card; the
   next request resumes the same checkpoint on **any** replica.

## Why this shape
- **Stateless API + durable checkpoints** → horizontal scale and zero-downtime deploys.
- **Tools behind MCP servers** → each domain team owns its server, its scaling, its SLO.
- **One choke point per external dependency** (router for models, hub for tools) → retries,
  timeouts, breakers and tracing are written once.
- **Deterministic guards around a probabilistic core** → safety properties hold even if the model,
  the provider, or the prompt regresses.

See: [agent-graph.md](agent-graph.md) · [rag-pipeline.md](rag-pipeline.md) ·
[mcp-layer.md](mcp-layer.md) · [context-engineering.md](context-engineering.md) ·
[safety-and-guardrails.md](safety-and-guardrails.md) · [data-model.md](data-model.md) ·
[api-reference.md](api-reference.md)

## Chat and confirmation

```mermaid
sequenceDiagram
    actor Person
    participant API as FastAPI
    participant Graph as LangGraph
    participant State as Checkpoints
    participant Hub as Scoped MCP tools
    Person->>API: Send message
    API->>Graph: Authenticated member and thread
    Graph->>Graph: Guard and deterministic emergency check
    alt Emergency rule matches
        Graph-->>Person: Emergency instructions through SSE
    else Read or policy request
        Graph->>Hub: Read tool when needed
        Hub-->>Graph: Scoped result
        Graph->>Graph: Retrieve evidence, answer and verify
        Graph-->>Person: Final answer through SSE
    else Write proposed
        Graph->>State: Save pending action
        Graph-->>Person: Interrupt and confirmation card through SSE
        Person->>API: Approve or decline
        API->>Graph: Resume authenticated thread
        Graph->>State: Load pending action
        opt Approved
            Graph->>Hub: Execute with member identity and idempotency key
            Hub-->>Graph: Write result
        end
        Graph-->>Person: Verified outcome through SSE
    end
```

## WhatsApp and reminders

```mermaid
flowchart LR
  Meta["Meta webhook"] --> Gate["Signature check and inbound deduplication"]
  Gate --> Link["Resolve verified number to member"]
  Link --> Agent["Same LangGraph agent"]
  Agent --> Prompt["Single-use confirmation for writes"]
  Prompt --> Agent
  Agent --> Outbox["Outbox"]
  Scheduler["Vaccine reminder sweep"] --> Outbox
  Simulator["Sample simulator"] --> Agent
  Outbox --> Worker["Delivery worker"]
  Worker -->|Meta credentials and template configured| Cloud["WhatsApp Cloud API"]
  Worker -->|Demo| Sim["Simulated delivery"]
```

## CI and evals

```mermaid
flowchart TD
  Change["Push or pull request"] --> Install["Install runtime lock and dev tools"]
  Install --> Lint["Ruff and Mypy"] --> Tests["Backend tests and Postgres service"]
  Tests --> Golden["Golden and counterfactual gates"] --> Heldout["Held-out safety thresholds"]
  Heldout --> Audit["Dependency audit and evidence"]
  Change --> Web["Web types, unit tests, build and Chromium"]
  Change --> Infra["Terraform validation and Compose build"]
  Schedule["Schedule or manual dispatch"] --> Credential{"Provider credential present?"}
  Credential -->|Yes| Model["Provider-backed golden run"]
  Credential -->|No on schedule| Skip["Record skip"]
  Credential -->|No on manual run| Fail["Fail credential check"]
```

## Consent and telemetry boundaries

```mermaid
flowchart LR
  Person["Signed-in member"] --> API["API resolves member identity"]
  API --> Hub["Tool hub injects identity"]
  Hub --> MCP["MCP checks caregiver grant, scope and expiry"]
  MCP --> Records[("Family records")]
  API --> Internal[("Access-controlled internal traces")]
  Internal --> Export["OTLP filter · known criteria and counts"]
  Export --> Collector["Optional external collector"]
```
