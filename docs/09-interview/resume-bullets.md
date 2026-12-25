# Resume bullets

> Replaced on 2026-12-25 by [resume_sahay.md](resume_sahay.md). The numbers below are old.

**Sahay | Grounded family care assistant** · [Source](https://github.com/Ravikiranreddybada/sahay) · [Demo](https://sahay-web-nu.vercel.app/) · [Evidence](https://sahay-web-nu.vercel.app/metrics)

1. Built an 11-node LangGraph care assistant with 23 tools across five MCP servers, explicit confirmation for agent-proposed writes, session-scoped tool calls, durable checkpoints, and hybrid retrieval. Modeled capacity for a 100,000-DAU design target.
2. Implemented deterministic emergency routing on matched English, Hinglish, and Devanagari inputs, a nine-check grounding verifier, and 13 OWASP-mapped threat rules. Added scoped, expiring caregiver consent, account export, and conversation erasure.
3. Built an offline CI eval harness with 78 golden cases, 24 held-out cases, and 141 counterfactual variants across 15 scenarios. Added OTLP/JSON with GenAI conventions, Prometheus metrics, Docker Compose, and AWS Terraform configuration.

| Topic | Evidence and scope |
|---|---|
| Runtime | One LangGraph agent with five domain tool servers. PostgreSQL checkpoints, Redis admission and turn locking, transport service auth, and user-scoped idempotency support the design. Scope security claims to the controls and tests demonstrated. |
| Models and retrieval | Claude and Gemini adapters, hosted Gemini on the demo, and a deterministic offline engine. BM25 and vector search are fused with RRF. The default vector representation uses hashed word features. Neural embeddings require a configured embedding service. |
| Cost | ₹2.3 per four-turn conversation is a model. The separate live Gemini sample estimated about ₹0.65 from 10 completed turns at list prices. [Cost methodology](../04-system-design/cost-model.md) |
| Quality | Offline cases passed 78/78 and 24/24 with agreement across the 141 variants. The recorded Gemini run passed 62/78 golden and 21/24 held-out. Gemini counterfactual results stopped at 73 variants because of quota. These are project-authored fixtures. [Eval strategy](../06-evals/eval-strategy.md) |
| Tracing | The OTLP exporter publishes structured metadata, including known verifier criteria. Free-text diagnostics stay in the internal trace store. [ADR](../05-decisions/ADR-0022-otlp-export-privacy-allowlist.md) |
| Delivery | Quote a test count only with the run, revision, and skips attached. Terraform configuration has been validated and AWS apply has not been run. The public demo is deployed on Vercel and Render. CI status is available in [Actions](https://github.com/Ravikiranreddybada/sahay/actions). |
| WhatsApp | Implemented the Cloud API webhook and outbox and exercised the simulator. Real delivery needs a Meta app, registered number, token, and an approved reminder template. |
| Incidents | The log records 32 numbered incidents across build, audit, and demo work. The October audit is INC-009–016. [Incident log](../07-debugging/incident-log.md) |
