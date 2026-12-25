# Sahay — multi-tenant healthcare AI platform that checks the record first and asks before it acts

**Project sub-header:** Sahay — Multi-Tenant Healthcare AI Platform for Hospitals, Clinics, Labs, Insurers and Families
**Repository:** https://github.com/Ravikiranreddybada/sahay
**Reviewed source:** `origin/main` at `bb46d2d`, 2026-12-25 (history was rewritten that day, so older commit ids changed). Bullets and counts were taken at `a573dfb`, before the audit fixes were merged.
**Resume links:** GitHub https://github.com/Ravikiranreddybada/sahay · Live Demo https://sahay-web-nu.vercel.app/
**Other links:** [Demo with no login](https://sahay-web-nu.vercel.app/demo) · [Family app](https://sahay-web-nu.vercel.app/app) · [Measured results](https://sahay-web-nu.vercel.app/metrics) · [API health](https://sahay-api-ki2z.onrender.com/healthz)
**Project status:** Built, tested in CI, and deployed as a public demo with made-up data (2026-12-25). No real patients or clients. The AWS Terraform was never applied. WhatsApp runs as a simulator.

**Tech stack line (select for the role):** Python · FastAPI · LangGraph · MCP · Gemini · hybrid RAG (BM25 + dense + RRF) · PostgreSQL · Redis · OpenTelemetry · Docker · GitHub Actions · Next.js · React · TypeScript

> To refresh this file, say **"update resume_sahay"**. The steps are at the [end](#update-steps).

## What the project does

Sahay is a product, not one chatbot. It has three parts on one engine:

| Part | Who uses it | What it does | Status |
|---|---|---|---|
| Organisation platform | A hospital, clinic, laboratory or insurer, and its patients | Each one has its own assistant, documents, doctors, colours and console, and chooses its agents | In the public demo, with four invented organisations |
| Family app | A person who cares for a family | Medicines, lab trends, claims, vaccines, consent, in English, Hindi and Hinglish | In the public demo |
| Client workspace | Staff of a real client | Staff roles, hospital records (FHIR R4), reports, website chat, webhooks, Slack, Gmail and Calendar | Built and tested with stand-ins. Off in the public demo. No client yet |

**The ten agents** (`backend/sahay/tenancy/catalog.py`): Safety, Knowledge and Hand-off are always on. An organisation chooses from Doctor finder, Appointment, Report, Medicine, Billing and insurance, Care journey, and Pharmacy order.

**How they work together:** an agent is a named group of tools and rules. One LangGraph graph of 11 nodes picks the path for each turn. If an agent is off, the tool hub refuses its tools, even when the model asks. The agents do not talk to each other. This was a choice: one graph costs less and is easier to test.

## Resume bullet pool — three core topics

Paste the text in the quote blocks. Each one is 180–300 characters, and each fact is true on `main`. Together they answer, in order: what is it, what was hard, how do you know it works.

### 1. What it is: one engine, many organisations, ten agents `[AI/ML, full-stack, backend]`

> Built a multi-tenant healthcare AI platform, designed to serve 1 lakh daily users: a hospital, clinic, lab and insurer each run an assistant on one LangGraph engine with up to 10 agents, and bookings wait for the patient's approval.

Evidence: `AGENTS` (10) and `ORGS` (4) in `backend/sahay/tenancy/catalog.py`; 11 nodes in `backend/sahay/agent/graph.py`; `test_switching_an_agent_off_stops_its_tools` in `backend/tests/test_tenancy.py`; `test_write_requires_confirmation_and_is_idempotent` in `backend/tests/test_agent.py`. The 1 lakh figure is a [capacity plan](../04-system-design/capacity-estimation.md), not traffic.

### 2. What was hard: the model must not decide medicine safety `[AI/ML, backend, health]`

> Engineered the safety layer so the LLM never decides if two medicines are safe: a database lookup flags duplicates and interactions by molecule, and a 9-check verifier blocks invented numbers, fake citations and unsupported "safe" claims.

Evidence: `check_medication_safety` in `backend/sahay/mcp_servers/servers.py`; `backend/sahay/health/catalog.py`; `CRITERIA` (9 names) and `verify_draft` in `backend/sahay/agent/verify.py`. The interaction table is a small demo set, not a clinical reference.

### 3. How we know: measured search and a gate on each change `[AI/ML, search, MLOps]`

> Raised document-search recall@5 from 0.58 to 0.94 on an offline benchmark of 81 English, Hindi and Hinglish questions by replacing hashed vectors with bge-m3 embeddings and a reranker; gated CI on 78 golden and 141 counterfactual tests.

Evidence: table in [rag-pipeline.md](../03-architecture/rag-pipeline.md); `backend/evals/retrieval_benchmark.py`; eval steps in `.github/workflows/ci.yml`. The public demo uses Gemini embeddings (recall@5 0.93, same questions), not bge-m3. Say this if asked.

## Optional alternatives and role guidance

| Role | Use |
|---|---|
| AI/ML engineer | 1, 2, 3 |
| Backend or SDE (Amazon, Microsoft) | 1, A, C. Use B in place of C for a security or multi-tenant role |
| Full-stack or product | 1, E, A |
| Platform or reliability | A, B, D |

### A. Correct under retries and races `[SDE, backend]`

> Prevented duplicate bookings when a request is retried or two people pick one slot, using a compare-and-set slot update, per-user idempotency keys and a Redis lock per chat; PostgreSQL checkpoints resume pending approvals after a restart.

Evidence: `_take_slot` and `book_consultation` in `servers.py`; `MCPHub.idempotency_key` in `hub.py`; `backend/tests/test_storage.py` (`test_redis_turn_lock_serialises_across_agents`, `test_postgres_checkpointer_resumes_confirmation_across_restarts`, `test_postgres_domain_store_supports_mcp_compare_and_set_write`). The Redis lock test uses a fake Redis in memory. Gap: no test sends two people to one slot at the same moment. The guard for that is the SQL condition.

### B. Tenant isolation in the database `[SDE, security, platform]`

> Isolated each hospital's data with PostgreSQL row-level security on every client table, so a query that forgets the tenant returns no rows; the API refuses to start if a table is unlocked or its database role can bypass the policy.

Evidence: `backend/sahay/store/lock.py`; `backend/tests/test_live_lock.py` (runs on real PostgreSQL in CI). This is for real client installs. The public demo separates organisations in the application only.

### C. Load test with a clear scope `[SDE, backend]`

> Load-tested the FastAPI service at 50 chat turns/s with 119 ms p95 latency and zero HTTP errors (4 workers, PostgreSQL, LLM time excluded); per-tenant limits kept 20 normal tenants at 211 ms p95 while one noisy tenant sent 40 turns/s.

Evidence: both tables in [load-testing.md](../04-system-design/load-testing.md); `backend/loadtest/`. These are two separate local tests on different machines.

### D. A failure found and fixed `[SDE, reliability]`

> Cut the wait when one hospital's system is down from up to 31.6 s to about 8 s in a multi-tenant load test, by removing a one-at-a-time cache wait, putting the call queue inside the time limit and capping each tenant's share of calls.

Evidence: "The test found two faults" in [load-testing.md](../04-system-design/load-testing.md). The systems were stand-ins on one computer.

### E. The client side of the product `[full-stack, integrations]`

> Developed the client workspace of the platform: staff roles, read-only FHIR R4 hospital records, an embeddable website chat, signed webhooks, and Slack, Gmail and Google Calendar actions over MCP that wait for staff approval; tested with simulated services.

Evidence: [feature-status.md](../11-platform/feature-status.md); `backend/sahay/connections/`; `backend/sahay/tenancy/widget.py`; `test_client_connections.py`, `test_client_records.py`, `test_alerts_and_webhooks.py` and `test_live_people.py` in `backend/tests/`. Switched off in the public demo. No real service or client was used.

### F. The family app, in place of bullet 1 `[health, consumer product]`

> Built a healthcare assistant that lets Indian families ask about medicines, lab reports and claims in English, Hindi or Hinglish; a LangGraph agent with 27 MCP tools answers from their records and waits for approval before it books, moves or cancels anything.

Evidence: 27 tools on 5 servers in `backend/sahay/mcp_servers/servers.py`; `backend/tests/test_agent.py`.

## How the bullets are written

Amazon and Microsoft publish resume tips. They do not publish how they shortlist, so nobody can promise a result. These rules come from pages opened on 2026-12-25.

| Rule used here | Source |
|---|---|
| Say what you achieved, not your duties. Use numbers where you can; not every bullet needs one | [Amazon resume tips](https://www.aboutamazon.com/news/workplace/amazon-job-application-resume-writing-tips) |
| Use the words of the job's basic and preferred qualifications, only when they are true. Keep one page | Same page, and [Amazon recruiters](https://www.aboutamazon.com/news/workplace/applying-at-amazon-7-tips-from-recruiters) |
| Use a simple DOCX or PDF with no tables or images. A parser reads it first. Write out short forms that outsiders may not know | [Microsoft careers FAQ](https://careers.microsoft.com/v2/global/en/transparency.html) |
| Use the job description as the keyword guide. Student projects count | [Microsoft internships](https://careers.microsoft.com/v2/global/en/universityinternship) |
| Give a project a clear name and purpose, then two or three short bullets about impact | [Microsoft educator blog](https://techcommunity.microsoft.com/blog/educatordeveloperblog/how-to-create-an-outstanding-resume---part-2/3753829) |
| "Accomplished X as measured by Y by doing Z", with a baseline. **This is Google's formula**, not Amazon's or Microsoft's | [Google guide, PDF](https://services.google.com/fh/files/misc/resume-writing-tips-for-veterans-2021.pdf) |

Check for each bullet:
1. One idea. A person who does not know the project understands it in one read.
2. Result or problem first, then how, then proof.
3. Few numbers, and each one has its condition in the same bullet.
4. No list of tools without a reason. The stack line holds the tools.
5. You can explain it for five minutes, with its limit.

## Evidence map

| Claim or feature | Evidence | What was verified | Limit |
| --- | --- | --- | --- |
| 11-node agent | `main`: `agent/graph.py` | Counted 11 nodes | The number says nothing about quality |
| 10 agents, 4 organisations | `main`: `tenancy/catalog.py`, `tests/test_tenancy.py` | Counted; a test shows that an agent that is off cannot act | An agent is a group of tools and rules, not a separate model |
| 27 tools, 5 servers | `main`: `mcp_servers/servers.py` | Counted `.tool` functions | The branch has 28 |
| Approval before a write | `main`: `tests/test_agent.py` | Test in the green CI run | Covers writes that the agent proposes |
| Medicine lookup | `main`: `servers.py`, `health/catalog.py` | Read the code | Small demo table; no pharmacist checked it |
| 9-check verifier | `main`: `agent/verify.py` | Counted the names | Fixed rules; can block a good answer |
| 13 threat rules | `main`: `safety/rules/threat_rules.yaml` | Counted 13 ids; four OWASP LLM categories | Does not cover the full Top 10 |
| Emergency rules before any model | `main`: `safety/triage.py` | Read the code | No clinical review. Do not claim that it finds every emergency |
| Row-level security | `main`: `store/lock.py`, `tests/test_live_lock.py` | Tests in CI on PostgreSQL | Not used by the demo |
| Safe retries | `main`: `servers.py`, `hub.py`, `tests/test_storage.py` | Read the code and the tests | See the gap in bullet A |

## Metrics and measurement conditions

| Metric | Value | Method and sample | Environment/date | Evidence |
| --- | --- | --- | --- | --- |
| Search recall@5 | 0.58 → 0.94 | Hashed vectors against bge-m3 + reranker, both with BM25; 81 questions written by the author | Local, 2026-12-11 | [rag-pipeline.md](../03-architecture/rag-pipeline.md) |
| Search MRR@5 | 0.42 → 0.90 | Same test. The reranker takes 3.1 s for a query on CPU. Hinglish recall@5 stays at 0.58 | Local, 2026-12-11 | Same |
| Offline evals | 78/78, 24/24, 141 consistent runs | Rules engine, no model. A regression gate, **not** model quality | Local, 2026-10-18; runs in CI | [eval-strategy.md](../06-evals/eval-strategy.md) |
| Gemini Flash-Lite, golden | 62/78 | One paced run; 11 cases also used the offline fallback | 2026-12-17 | Same |
| Gemini Flash-Lite, held-out | 21/24 | One paced run | 2026-12-17 | [model-comparison.md](../06-evals/model-comparison.md) |
| Load, 4 workers | 50 turns/s, p95 119 ms, 0 HTTP errors | 60 s, offline engine, PostgreSQL | One 32-core machine, 2026-12-11 | [load-testing.md](../04-system-design/load-testing.md) |
| Load limit | 129 of 150 turns/s, p95 15.1 s | Same setup | Same | Same |
| Noisy tenant | Normal tenants p95 211 ms | 20 normal tenants, 11 s a phase | One 8-core Mac, 2026-12-24 | Same |
| Dead hospital system | Up to 31.6 s → p99 8.1 s | 44 turns to a stand-in system | Same | Same |
| Backend tests | 957 passed, 7 skipped | CI on `main`, PostgreSQL service | 2026-12-25 | [CI run](https://github.com/Ravikiranreddybada/sahay/actions/runs/51759155145) |
| Backend tests, branch | 1107 passed, 22 skipped | Local run of `59df320`, no PostgreSQL. Do not mix with the CI number | 2026-12-25 | Run for this file |
| Web tests | 63 unit tests; 157 browser checks | Same CI run | 2026-12-25 | [CI run](https://github.com/Ravikiranreddybada/sahay/actions/runs/51759155145) |
| Model cost | About ₹0.65 for 4 turns | Estimate from 10 live Gemini turns at list price | 2026-12-11 | [cost-model.md](../04-system-design/cost-model.md) |
| Model cost, design | ₹2.3 for 4 turns | **Calculated** on other models' prices, not measured | Design | Same |

## Link and deployment checks

- GitHub: public, HTTP 200, 2026-12-25.
- Live demo: `/`, `/demo`, `/app` and `/metrics` gave HTTP 200, 2026-12-25. HTTP check only; no chat was tested for this file.
- Other endpoints: API `/healthz` and `/readyz` gave HTTP 200 and `{"status":"ok"}`, 2026-12-25.
- Deployment evidence: the deployed commit was not established.

## Key ATS keywords supported

Python · FastAPI · LangGraph · LLM agents · tool calling · Model Context Protocol (MCP) · human-in-the-loop · retrieval-augmented generation (RAG) · hybrid search · BM25 · embeddings · reranking · reciprocal rank fusion · LLM evaluation · hallucination detection · guardrails · prompt-injection defence · PII redaction · Gemini · PostgreSQL · row-level security · multi-tenancy · Redis · distributed locking · idempotency · optimistic concurrency · circuit breaker · load testing · OpenTelemetry · Prometheus · Docker · GitHub Actions · CI/CD · pytest · Next.js · React · TypeScript · Playwright

## Accuracy and wording boundaries

- Scale: always "designed to serve 1 lakh daily users". Never "serves".
- Search: always "offline benchmark". Do not say that the demo has this result.
- Load: always say that LLM time is excluded.
- Do not write that evals pass 100 % without "offline regression gate".
- Do not use ₹2.3 as a measured cost.
- "10 agents" is correct: it is the product's own list. If asked, say: "Each agent is a set of tools and rules. One graph runs them, and the hub enforces the limits." Do not say that ten models talk to each other.
- Separate prompts for each specialist exist but are off. On one local model they did not score better ([eval-strategy.md](../06-evals/eval-strategy.md)).
- Client workspace: say "tested with simulated services". Do not say that a hospital uses it.
- Claude: an adapter exists, but no Claude run is recorded. The demo uses Gemini.
- Terraform (AWS): written, never applied. Do not write "deployed on AWS".
- WhatsApp: adapter and simulator. No real message was sent.
- Do not write "clinically validated", "HIPAA compliant" or "used by hospitals".

**Merged on 2026-12-25, not yet counted in the bullets. Check before use:** booking in normal words ("the 10:00 one"), visitor phrase evals, a 28th tool, and hosted Gemini embeddings (recall@5 0.93 on the same 81 questions; switched on in the demo after this file was made).

## Parked details

- Consent for family records that has a scope and an end date; account export and history erasure.
- Aadhaar (Verhoeff) and card (Luhn) checksums in PII redaction.
- Semantic cache keyed on prompt and document version; circuit breaker with an offline fallback engine.
- FHIR R4 import and export for a person; standard reports in English and Hindi; expiring report links.
- An outside gateway that lets another assistant read a person's records after consent.
- The reminder tool again in Java 21 and Spring Boot (`mcp-java/`). The demo does not run it.

## Update steps

When the owner says **"update resume_sahay"**:

1. Read the commit in **Reviewed source**. Run `git fetch`, then check **every** local and remote branch: `git log origin/main..<branch> --oneline`. Read what is new in `main` since that commit.
2. Take facts from `origin/main` only. Put work from other branches in "On the branch".
3. Read `PRODUCT.md` and `docs/11-platform/` first, so that the bullets show the whole product. Count again from the code: agents, organisations, nodes, tools, verifier checks, threat rules, eval cases.
4. Take test numbers from the last green CI run on `main`. Copy new measurements only with date, sample and conditions.
5. Check each public link again.
6. Before you change or add a bullet, read the sources in "How the bullets are written" again, and look for newer Amazon and Microsoft guidance. Then use the five checks.
7. Change only what is different. If a new result is stronger than a current bullet, replace that bullet; keep three core topics.
8. Check that each quoted bullet is 180–300 characters and that each number in it has a row above.
9. Copy the result to the owner's private resume source file (path in `CLAUDE.local.md`). Change relative links to GitHub links.
10. Update the commit and the dates. Tell the owner what changed and which claims need a decision.

This repository is public. Do not add phone, email, pay, account ids, secrets, or open security problems.
