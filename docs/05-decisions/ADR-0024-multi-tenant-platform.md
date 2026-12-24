# ADR-0024: One engine for many organisations, with no new infrastructure

**Context.** Sahay was one assistant for families. It must now show how hospitals, clinics, laboratories and insurers
can each have their own assistant (2026-12-24). The public demo has one 512 MB API instance.
**Decision.** The organisation is a claim in the signed session. A code catalogue gives its agents, documents and
doctors; a settings row per visitor holds the changes. The hub enforces the tool list. One LangGraph graph serves all.
**Alternatives considered.**

| Option | Used? | Reason |
|---|---|---|
| A deployment per organisation | no | Four idle services for a demo; still right for a large customer with its own data rules |
| One model agent per domain, talking to each other | no | More model calls and failure points; one graph passes the same tests |
| Editable system prompt per tenant | no | A tenant could remove the safety rules |
| Qdrant or another vector service | no | Small document sets; pgvector code exists for growth |
| Celery | no | Background work already uses an outbox and a worker |
| Kubernetes | no | One instance; an AWS design is documented separately |
| LiteLLM | no | `llm/router.py` already gives tiers and fallback |
| NeMo Guardrails | no | Safety is fixed rules plus a verifier, with tests |

**Consequences.** + Adding an agent switch, brand or document set needs no new service. + Tenant isolation is tested in
one place. − A new organisation needs a deploy. − Isolation depends on application checks; row-level security is the
next step before real tenants. − All organisations share the same limits.
