# Resume bullets

Checked against the code on 2026-12-10. Keep wording and numbers in step with the code.

**Project line:** Sahay — Agentic Care Assistant for Orders, Lab Reports, Claims, Vaccination & Family Health Records (designed to serve 1 lakh daily active users)

**Links:** GitHub https://github.com/Ravikiranreddybada/sahay · Live demo https://sahay-web-nu.vercel.app/

**Tech stack:** Python · FastAPI · LangGraph · MCP · Claude and Gemini adapters · hybrid RAG (BM25 + vector + RRF) · PostgreSQL · Redis · OpenTelemetry (OTLP, GenAI conventions) · Prometheus · WhatsApp Cloud API · Docker Compose · Terraform (AWS) · GitHub Actions · pytest · Next.js · React · TypeScript

## Short versions (180–300 characters, put all three on every resume)

1. Built a LangGraph care assistant (11 nodes, 5 MCP servers, 22 tools), designed to serve 1 lakh daily users, with human confirmation for every write, server-injected user IDs against IDOR, durable checkpoints, hybrid RAG, circuit breaking and semantic caching.
2. Engineered health-safety guardrails: LLM-free emergency triage (English, Hinglish, Devanagari), a 9-check grounding verifier, 13 prompt-injection rules mapped to OWASP LLM Top 10, PII redaction, data export/erasure and expiring caregiver consent for family records.
3. Built a CI eval gate (78 golden, 24 held-out and 141 counterfactual-fairness runs on a deterministic engine) with 360+ tests, OpenTelemetry tracing, Prometheus metrics, Docker Compose and Terraform for AWS; logged 32 incidents with causes and fixes.

## Long versions

### 1. Agent runtime
Architected a healthcare care assistant, designed to serve 1 lakh daily active users, on an 11-node LangGraph state machine (guard, emergency, classify, plan tools, confirm, retrieve, answer, verify, handoff, smalltalk, finalize) with bounded loops, `interrupt()` confirmation for every write, durable PostgreSQL checkpoints and a per-thread turn lock (Redis across replicas). Tools are served by 5 MCP servers (22 tools), in-process or over Streamable HTTP with service-token auth; the hub injects `user_id` and per-user idempotency keys, so the model cannot ask for another user's data and a retried booking is not made twice. Retrieval fuses BM25 and vector search with RRF over structure-aware chunks with a version gate. Model tiers, retries, a circuit breaker, a semantic cache keyed on prompt and KB version, Redis rate limiting and an offline fallback cover LLM outages. The same agent serves a WhatsApp Cloud API webhook and queues each vaccine reminder once. Modelled cost: ₹2.3 per conversation.

### 2. Trust layer
Engineered the safety layer: deterministic emergency triage in English, Hinglish and Devanagari with zero LLM calls; a deterministic grounding verifier scoring 9 criteria (citation integrity, citation present, live data used, numbers grounded, IDs grounded, medical boundary, action honesty, no safety verdicts, interactions only from the medicine database); PII redaction with Aadhaar and card checksums, also applied to traces and the outbox; a 13-rule threat pack mapped to the OWASP LLM Top 10 that drops a session to read-only and strips indirect-injection lines from tool and KB data; DPDP Act data export and history erasure; and scoped, expiring caregiver consent enforced inside the MCP server.

### 3. Delivery and observability
Built the CI quality gate: 78 golden and 24 held-out end-to-end cases plus a counterfactual-invariance suite (141 runs) checking that gender, age, name, locality and language do not change the decision, with hard gates on emergency recall, write confirmation, cross-user leakage and counterfactual consistency. Every turn is traced in an own span store with OTLP/JSON export using OpenTelemetry GenAI conventions behind a privacy allow-list. 360+ tests (real PostgreSQL, fakeredis with Lua, remote MCP over HTTP), a Docker Compose stack, Terraform for AWS and GitHub Actions CI; 32 incidents logged with causes and fixes.

### Extra (use when the role fits)
Built family health features and a Next.js app: brand-to-molecule mapping, duplicate-molecule and recorded-interaction flags, lab trends across labs and units, doctor-visit brief, vaccination and surgery journeys, voice input, live node stream with confirm cards, WhatsApp simulator and trace waterfall.

## What not to claim

| Do not say | Why | Say instead |
|---|---|---|
| "serves 1 lakh users" | No production traffic. | "designed to serve" |
| "multi-agent" | One LangGraph agent with 5 tool servers; there are no cooperating agents. | "agentic", "agent with 5 MCP tool servers" |
| "sends exactly-once" | Reminders are queued once; delivery is at-least-once, and no real number is connected. | "queues each reminder once" |
| "costs ₹2.3" | It comes from the [cost model](../04-system-design/cost-model.md), not a bill. | "modelled at ₹2.3" |
| "Terraform-provisioned" | `terraform apply` has never been run. | "Terraform for AWS (validated, not applied)" |
| eval scores for Claude or Gemini | The gate runs on the deterministic offline engine. | "on a deterministic engine" |
| "neural / dense embeddings" | The default embedder is hashed word features; a neural one needs a TEI endpoint. | "vector search" |
| "blocks every deploy" | CI checks pushes and PRs; the demo hosts deploy from `main` without waiting for it. | "CI quality gate" |
| "medical reference" | The interaction table is a small demo set. | "recorded interactions from a curated demo set" |
