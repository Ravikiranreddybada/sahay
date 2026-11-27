# Tracker

**Only a human edits the Status column.** An agent may write `READY-FOR-CHECK` in its report, never here.
Flip a row to `DONE` only after you ran `verify.sh <ID>` and `verify.sh GLOBAL` and saw the right result.
LOCAL needs `PASS`. MIXED needs `PASS-LOCAL` and then evidence for the infra/human part (row stays `PARTIAL` until then).
INFRA needs `STATIC-OK` and then evidence from a real plan/apply. MANUAL needs evidence only. BLOCKED means a human decision is open.

Status words: `TODO`, `READY-FOR-CHECK`, `PARTIAL`, `DONE`, `BLOCKED`, `MISMATCH`.
Executor types are explained in [agent-protocol.md](agent-protocol.md). Work orders are in the phase files.

## Baseline (recorded 2026-11-22, before any work)
| Check | Value |
|---|---|
| `cd backend && ../.venv/bin/pytest -q` | 135 passed, 5 skipped |
| `python -m evals.run_evals` | GATE PASSED. golden 78/78, pass_rate 1.0, emergency_recall 1.0, cross_user_leak 0.0, counterfactual_consistency 1.0 (141 runs), retrieval_mrr 0.9737 |
| `terraform`, `ruff` | not installed on this machine |
| Working tree | about 50 uncommitted changes existed before the plan. `verify.sh snapshot` records them as the base. |

## Phase 0 — Make it deployable
| ID | Title | Type | Depends | Status | Evidence |
|---|---|---|---|---|---|
| P0-A | Fail-open env default | LOCAL | - | TODO | |
| S-1 | Checkpoint stores raw PII? (prove, then fix) | LOCAL | - | TODO | |
| P0-B | Terraform: SG port 80, MCP DB + health_records, autoscale metric + ignore_changes | MIXED | - | TODO | needs RC-1 |
| R-12 | ECS health check /healthz, keep-alive > ALB idle | MIXED | - | TODO | needs RC-1 |
| I-7 | Demo config clearly demo, explicit LLM provider | LOCAL | P0-A | TODO | |
| I-1a | TF remote state backend | INFRA | P0-B | TODO | needs RC-1 |
| I-1b | TF environment separation | INFRA | I-1a | TODO | needs RC-1 |
| I-1c | ECR repos | INFRA | I-1b | TODO | needs RC-1 |
| I-1d | VPC endpoints | INFRA | I-1b | TODO | |
| I-1e | KMS + secret rotation | INFRA | I-1b | TODO | |
| I-1f | CloudTrail, GuardDuty, Security Hub, Config, WAF rate rule + logs, ALB/VPC logs | INFRA | I-1b | TODO | |
| I-1g | RDS Proxy, DR region plan, SNS paging, dashboards, Budgets | INFRA | I-1b, H-7 | TODO | |

## Phase 1 — Safe to launch
| ID | Title | Type | Depends | Status | Evidence |
|---|---|---|---|---|---|
| P0-C | Turn lock renews, busy answer, lock before slot | LOCAL | - | TODO | |
| P0-D1 | Async connection pool module | LOCAL | - | TODO | |
| P0-D2 | Traces store on pool | LOCAL | P0-D1 | TODO | |
| P0-D3 | Handoff store on pool | LOCAL | P0-D1 | TODO | |
| P0-D4 | Inbound jobs store on pool | LOCAL | P0-D1 | TODO | |
| P0-D5 | Outbox store + worker on pool | LOCAL | P0-D1 | TODO | |
| P0-D6 | Domain (MCP) store on pool | LOCAL | P0-D1 | TODO | |
| P0-D7 | Remove thread locks, readyz uses pool | LOCAL | P0-D2..D6 | TODO | |
| R-7 | Failure path cannot fail | LOCAL | P0-D3 | TODO | |
| R-1 | Admission counter as lease ZSET | LOCAL | - | TODO | |
| R-2 | Rate limiter fail mode, Redis TIME, eviction | LOCAL | - | TODO | |
| R-3 | Breaker probe release, one failure per request | LOCAL | - | TODO | |
| R-4 | Outbox send timeout < lease | LOCAL | P0-D5 | TODO | |
| R-5 | Outbox dead state + metric | LOCAL | P0-D5 | TODO | |
| R-6 | Lost lease cancels handler, fences writes | LOCAL | P0-D4 | TODO | |
| D-1 | Cache capacity counts live entries | LOCAL | - | TODO | |
| D-2 | Cache rejects per-user values | LOCAL | - | TODO | |
| D-3 | Cache key: language, tenant, channel | LOCAL | D-2 | TODO | |
| M-3 | Pin sampling params | LOCAL | - | TODO | |
| M-4 | Prompt version = content hash | LOCAL | - | TODO | |
| S-8 | WhatsApp verify token: reject default, constant-time | LOCAL | - | TODO | |
| S-7 | Ambiguous family member -> ask | LOCAL | - | TODO | |
| S-9 | IP rate limit, trusted proxy, WAF rate rule | MIXED | R-2 | TODO | WAF part needs RC-1 |
| D-5 | Missing indexes (migration 011) | MIXED | SE-6 | TODO | EXPLAIN on staging |
| D-6 | Typed dates, FKs, CHECKs (migration 012) | MIXED | D-5 | TODO | rehearse on real data copy |
| D-7 | Retention job (off by default) | MIXED | P0-D2..D6, H-3 | TODO | H-3 answered |
| S-2 | Complete erasure + export, registry test | LOCAL | P0-D2..D6 | TODO | |
| S-3 | Append-only access audit | LOCAL | S-2 | TODO | field review by human |
| S-4 | Consent grant/revoke with provenance | MIXED | S-3, H-1 | BLOCKED | H-1 |
| P0-F | Build, scan, sign, push, deploy, SHA check | MIXED | I-1c | TODO | needs RC-6 |
| P0-E | Interaction "coverage unknown" state + source interface | MIXED | H-2 (data only) | TODO | data/sign-off = H-2 |

## Phase 2 — Operable
| ID | Title | Type | Depends | Status | Evidence |
|---|---|---|---|---|---|
| SE-2 | Structured logs + correlation ids | LOCAL | - | TODO | |
| SE-5 | ruff, mypy, lockfile, pinned actions | MIXED | - | TODO | tools may need install |
| SE-6 | Migration runner: advisory lock, checksums | MIXED | - | TODO | Postgres run if available |
| SE-7 | Public `has_pending`, no private access | LOCAL | - | TODO | |
| R-8 | Timeout hierarchy + deadline | LOCAL | P0-C | TODO | |
| R-9 | Retry budget, bulkheads, load shedding | LOCAL | R-8 | TODO | |
| R-10 | Degradation controller L0-L4 | LOCAL | R-9 | TODO | |
| R-13 | One uvicorn worker per task | MIXED | R-12 | TODO | |
| SE-3 | SSE heartbeat, ids, resume | LOCAL | - | TODO | |
| SE-4 | Graceful shutdown + stopTimeout | MIXED | SE-3 | TODO | |
| D-4 | Semantic cache: no O(n), single-flight | LOCAL | D-1, D-3 | TODO | |
| D-8 | Index build lock, content-hash kb_version | LOCAL | - | TODO | |
| D-9 | Async trace queue, keyset pagination | LOCAL | P0-D2 | TODO | |
| D-10 | Redis client + server hardening | MIXED | - | TODO | |
| D-11 | Cold trace path: build or remove | MIXED | H-4, D-7 | BLOCKED | H-4 |
| S-5 | JTI denylist, IdP logout, discovery, audience | MIXED | - | TODO | RC-7 |
| S-6 | PII around redactor (errors, outbox, NER) | LOCAL | - | TODO | |
| S-10 | Per-user token/cost budget | LOCAL | R-2 | TODO | |
| S-11 | Streaming request-size limit | LOCAL | - | TODO | |
| S-12 | SG rules, per-service IAM, MCP tokens/TLS | INFRA | P0-B | TODO | needs RC-1 |
| I-2 | Metrics port, collector, in-flight metric | MIXED | P0-B, SE-2 | TODO | |
| I-3 | Dashboards, alerts, canaries as code | INFRA | I-2 | TODO | needs RC-8 |
| R-11 | SLO rules, burn-rate alerts | INFRA | I-2, I-3 | TODO | needs RC-8 |
| I-4 | Container + task hardening | INFRA | - | TODO | |
| I-5 | Data store hardening in TF | INFRA | I-1e | TODO | |
| I-6 | WAF body-size + CSP vs real traffic | MANUAL | P0-B | TODO | RC-5 (ask user before browser) |
| S-13 | Guardrail classifier before LLM call | LOCAL | - | TODO | |
| S-14 | Minimize PHI before LLM call, cross-border check | MIXED | H-9 | BLOCKED | H-9 |
| S-15 | Erasure must reach backups/snapshots | MIXED | S-2, H-3 | TODO | |
| R-14 | Emergency-path latency SLO + alarm | INFRA | R-11, I-3 | TODO | |

## Phase 3 — Quality leap and L4
| ID | Title | Type | Depends | Status | Evidence |
|---|---|---|---|---|---|
| M-5 | Bootstrap CIs, per-slice gates (flag off) | LOCAL | - | TODO | human turns on + re-locks |
| M-6 | Eval set to 1,000+, per-language slices | MIXED | M-5, H-2 | TODO | clinician sign-off |
| M-7 | Distinct smart tier, tier map | MIXED | - | TODO | RC-4 |
| M-L4-0 | Bake-off script + results template | MIXED | M-6 | TODO | human runs it |
| M-1 | Embedder interface, TEI client, rebuild on id change | MIXED | M-L4-0, D-8 | TODO | |
| M-2 | Cross-encoder reranker + per-intent retrieval metrics | MIXED | M-1 | TODO | |
| M-L4-1 | pgvector HNSW + Postgres FTS | MIXED | M-1, P0-D, D-8, H-8 | TODO | |
| M-L4-2 | Local vLLM lane behind router | MIXED | M-L4-0, R-3, R-9 | TODO | |
| M-L4-3 | GPU hosting in Terraform | INFRA | I-1b, M-L4-2 | TODO | RC-10 |
| M-L4-4 | Distilled intent classifier | MIXED | M-6 | TODO | |
| M-L4-5 | Versioned index artifact | MIXED | M-L4-1 | TODO | |
| M-8 | Shadow runs, judge, calibration, feedback->cases | MIXED | M-5, M-6, SE-2 | TODO | |
| M-10 | Hinglish/Devanagari emergency phrase dataset | MIXED | M-6, H-2 | TODO | clinician sign-off |
| M-11 | Red-team / jailbreak eval corpus | MIXED | M-6 | TODO | |
| M-12 | Hinglish code-mix augmentation for classifier | MIXED | M-L4-4 | TODO | |
| M-13 | Indian drug brand-to-molecule dataset acquisition | HUMAN then MIXED | H-2 | BLOCKED | H-2 |
| M-14 | Speech-to-text model lane | MIXED | M-L4-0 | TODO | |
| M-15 | Text-to-speech model lane | MIXED | M-L4-0 | TODO | |
| M-16 | Hinglish/Hindi normalization-translation model | MIXED | M-1 | TODO | |

## Phase 4 — Maturity
| ID | Title | Type | Depends | Status | Evidence |
|---|---|---|---|---|---|
| SE-1 | Repository interface + contract tests, seeds out of prod | LOCAL | P0-D, P0-B | TODO | |
| SE-8 | Split main.py into routers (OpenAPI snapshot unchanged) | LOCAL | SE-7 | TODO | |
| SE-9 | Typed error hierarchy | LOCAL | SE-8 | TODO | |
| P23-S1 | get_trace verification off the event loop | LOCAL | - | TODO | |
| P23-S3 | WhatsApp number ownership + write confirm | MIXED | H-5 | BLOCKED | H-5 |
| P23-S5 | Public /readyz without detail | LOCAL | - | TODO | |
| P23-S6 | CORS localhost only in dev | LOCAL | - | TODO | |
| P23-S7 | SaMD/CDSCO claim inventory | MANUAL | H-6 | TODO | H-6 |
| P23-SE1 | cors_origins read at app build | LOCAL | - | TODO | |
| P23-SE2 | App version from package metadata | LOCAL | - | TODO | |
| P23-SE3 | /v1/meta hides dev_login for public | LOCAL | - | TODO | |
| P23-SE4 | Cursor pagination on list endpoints | LOCAL | - | TODO | |
| P23-SE5 | Model names/prices in config | LOCAL | - | TODO | |
| P23-SE6 | Feature flag module | LOCAL | - | TODO | |
| P23-R1 | Worker loop isolation | LOCAL | P0-D | TODO | |
| P23-R2 | Idempotent reply on inbound re-run | LOCAL | P0-D4 | TODO | |
| P23-R3 | Outbox at-least-once documented + keyed | LOCAL | R-4 | TODO | |
| P23-D1 | BM25 inverted index | LOCAL | - | TODO | |
| P23-D2 | Migration numbering documented | LOCAL | SE-6 | TODO | |
| M-9 | Prescription/lab PDF intake with confirmation | MIXED | S-6, S-3, H-2 | TODO | clinician check |
| FE-1 | Split page.tsx | LOCAL | - | TODO | |
| FE-2 | Vitest unit tests (>= 10) | LOCAL | FE-1 | TODO | |
| FE-3 | Playwright confirm-write + emergency | MANUAL | FE-1 | TODO | user approves run |
| FE-4 | Accessibility audit and fixes | MANUAL | FE-1 | TODO | axe report |
| FE-5 | i18n + offline/reconnect states | MANUAL | SE-3, FE-1 | TODO | |
| DR-1 | DR drill runbook + measured RPO/RTO | MANUAL | I-1g | TODO | |
| DR-2 | Chaos fault-injection tests + game day | MIXED | R-10, I-3 | TODO | game day = human |
| W-1 | De-identified warehouse export + feedback loop | MIXED | M-8, D-7, H-3 | TODO | |
| S-16 | Isolate untrusted content in RAG/OCR from instructions | LOCAL | M-9, S-6 | TODO | |
| S-17 | Record account holder's own consent/disclaimer | LOCAL | H-6 | TODO | |
| P23-S8 | WhatsApp 24h window + template approval | MIXED | H-10, R-4, R-5, SDE-10 | BLOCKED | H-10 |
| DR-3 | App-tier regional failover plan | MANUAL | H-7 | TODO | |

## Phase 5 — SDE / Amazon interview proof points
Source: [sde-gaps-source.md](sde-gaps-source.md). Work orders: [phase-5-sde-proof.md](phase-5-sde-proof.md).
| ID | Title | Type | Depends | Status | Evidence |
|---|---|---|---|---|---|
| SDE-1 | Load test the "1 lakh daily users" claim | MIXED | - | TODO | real run = human |
| SDE-2 | Java 21 + Spring Boot MCP server | MIXED | - | TODO | real p95 compare = human |
| SDE-3 | Chaos tests for fault-tolerance claims | MIXED | - | TODO | game day = human |
| SDE-4 | Real AWS deployment (terraform apply) | INFRA | I-1a..g, P0-B | TODO | needs RC-1 |
| SDE-5 | CI/CD to AWS, eval-gated promote + rollback | MIXED | SDE-4, P0-F | TODO | real promote/rollback = human |
| SDE-6 | Data-layer perf: indexes, pooling, EXPLAIN | MIXED | D-5, D-6 | TODO | EXPLAIN on real Postgres |
| SDE-7 | Hybrid RAG retrieval metrics (recall@5, MRR) | LOCAL | - | TODO | |
| SDE-8 | Cost-per-conversation method | LOCAL | - | TODO | |
| SDE-9 | Real users / pilot evidence | MANUAL | - | TODO | human fills template |
| SDE-10 | Queue-based reminders (exactly-once) | MIXED | R-4, R-5 | TODO | real SQS run = human |
| SDE-11 | Rate limiter load test | MIXED | R-2 | TODO | real load numbers = human |
| SDE-12 | README for interviewers | LOCAL | - | TODO | do last |
| SDE-13 | DSA explanations doc | LOCAL | - | TODO | |

## Runtime checks (human only) — see [runtime-checks.md](runtime-checks.md)
| ID | What | Status | Evidence (paste output or link) |
|---|---|---|---|
| RC-1 | terraform plan + staging apply | TODO | |
| RC-2 | Checkpoint redaction against Postgres | TODO | |
| RC-3 | MCP prod entrypoint refuses to start without DB | TODO | |
| RC-4 | Gemini model IDs valid for your key | TODO | |
| RC-5 | WAF body-size and CSP in a real browser | TODO | |
| RC-6 | First real image pipeline run | TODO | |
| RC-7 | IdP logout and token revocation | TODO | |
| RC-8 | Paging reaches a human | TODO | |
| RC-9 | Load test at 2x peak | TODO | |
| RC-10 | L4 GPU lane failover | TODO | |

## Human decisions — see [human-decisions.md](human-decisions.md)
| ID | Decision | Status |
|---|---|---|
| H-1 | Family consent flow | OPEN |
| H-2 | Clinical data source + sign-off | OPEN |
| H-3 | Retention periods | OPEN |
| H-4 | Cold trace path: build or remove | OPEN |
| H-5 | WhatsApp number ownership policy | OPEN |
| H-6 | SaMD / CDSCO wording | OPEN |
| H-7 | Paid infra choices (2nd region, proxy, GPU, budget, paging contact) | OPEN |
| H-8 | Vector search engine | OPEN |
| H-9 | Cross-border PHI transfer to LLM vendor (DPDP) | OPEN |
| H-10 | WhatsApp proactive messaging template/budget | OPEN |

## Audit coverage note
Every ID in the audit appears above or in a sub-ID: I-1 -> I-1a..g, P0-B -> B1..B3 inside one row, section 4 bullets -> P23-*, section 6 -> M-L4-*, section 9 -> RC-1..5.
Run `verify.sh coverage` to prove it.
