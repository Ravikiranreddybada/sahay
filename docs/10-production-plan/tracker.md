# Tracker

Rules: [agent-protocol.md](agent-protocol.md). `TODO` -> `BUILT` (written and wired, **not** a test or approval claim), or `SKIPPED` with a reason.
`DEFERRED` rows block nothing ([deferred.md](deferred.md)). History up to 2026-11-28: [archive/tracker-2026-11-28.md](archive/tracker-2026-11-28.md).

## Summary (2026-11-29)
| Group | TODO | BUILT | DEFERRED |
|---|---:|---:|---:|
| A Core | 20 | 0 | 0 |
| B Models | 13 | 0 | 0 |
| C Platform | 11 | 0 | 0 |
| D Features | 9 | 0 | 0 |
| Already built | 0 | 78 | 0 |
| No build work | 0 | 0 | 8 |
| **Total work items** | **53** | **78** | **8** |

Runtime checks (RC) and decisions (H) are listed at the bottom and not counted.

## Phase A — Core
| ID | Title | Batch | Status | Note |
|---|---|---|---|---|
| P0-D5 | Outbox store and worker on pool | A1 | TODO | |
| P0-D6 | Domain store on pool | A1 | TODO | |
| P0-D7 | Remove thread locks; readyz uses pool | A1 | TODO | |
| R-4 | Send timeout under lease | A2 | TODO | |
| R-5 | Outbox dead state | A2 | TODO | |
| R-6 | Lost lease cancels handler | A2 | TODO | |
| P23-R1 | Worker loop isolation | A2 | TODO | |
| P23-R2 | Idempotent reply on re-run | A2 | TODO | |
| P23-R3 | At-least-once documented and keyed | A2 | TODO | |
| P23-SE6 | Feature flags | A3 | TODO | |
| D-7 | Retention job, off by default | A3 | TODO | |
| S-2 | Complete erasure and export | A3 | TODO | |
| S-3 | Access audit | A3 | TODO | |
| S-4 | Consent grant and revoke | A3 | TODO | |
| S-17 | Own consent and disclaimer | A3 | TODO | |
| P0-E | Interaction coverage unknown + source interface | A4 | TODO | |
| M-3 | Pin sampling parameters | A4 | TODO | |
| S-9 | IP rate limit, trusted proxy | A4 | TODO | |
| P23-S3 | WhatsApp ownership and write confirm | A4 | TODO | |
| P23-SE4 | Cursor pagination | A4 | TODO | |

## Phase B — Models
| ID | Title | Batch | Status | Note |
|---|---|---|---|---|
| ML-0 | Install serving and training libraries | B0 | TODO | |
| M-L4-2 | Serve local LLM with vLLM | B1 | TODO | adapter and router lane exist |
| M-1 | Serve embedder | B1 | TODO | client exists |
| M-2 | Serve reranker | B1 | TODO | client exists |
| S-13 | Guardrail model server | B1 | TODO | gate exists |
| M-16 | Normalizer model server | B1 | TODO | client exists |
| M-L4-1 | Wire pgvector index | B2 | TODO | index class and migration exist |
| M-L4-5 | Publish index artifact | B2 | TODO | hashing exists |
| M-14 | Speech-to-text server and wiring | B2 | TODO | adapter exists, unused |
| M-15 | Text-to-speech server and wiring | B2 | TODO | adapter exists, unused |
| ML-1 | Synthetic training dataset | B3 | TODO | |
| M-12 | Hinglish augmentation run | B3 | TODO | script exists |
| M-L4-4 | Train and load encoder classifier | B3 | TODO | Naive Bayes version wired |

## Phase C — Platform
| ID | Title | Batch | Status | Note |
|---|---|---|---|---|
| I-1e | KMS and secret rotation | C1 | TODO | partial |
| I-1f | Security services and logging | C1 | TODO | partial |
| I-1g | RDS Proxy, paging, dashboards, budgets | C1 | TODO | |
| S-12 | Internal TLS and token rotation | C1 | TODO | partial |
| D-11 | Remove unused trace S3/SQS | C1 | TODO | |
| P0-F | Build, scan, sign, push, deploy workflow | C2 | TODO | |
| SDE-5 | CD workflow with rollback | C2 | TODO | |
| SDE-4 | Apply-ready staging config and guide | C2 | TODO | apply is RC-1 |
| DR-1 | DR runbook | C3 | TODO | |
| DR-3 | App-tier failover runbook | C3 | TODO | |
| SDE-6 | PgBouncer, partition notes, EXPLAIN script | C3 | TODO | |

## Phase D — Features
| ID | Title | Batch | Status | Note |
|---|---|---|---|---|
| M-9 | Document intake with confirmation | D1 | TODO | |
| S-16 | Isolate untrusted content | D1 | TODO | |
| SDE-10 | Queue-based reminders | D1 | TODO | |
| P23-S8 | WhatsApp window and templates | D1 | TODO | |
| W-1 | De-identified export | D1 | TODO | |
| SDE-2 | Java MCP server | D2 | TODO | |
| SDE-8 | Cost per conversation | D2 | TODO | |
| SDE-12 | README for interviewers | D3 | TODO | |
| SDE-13 | DSA explanations | D3 | TODO | |

## Already built
Areas: [phase-built.md](phase-built.md).

| ID | Status |
|---|---|
| P0-A | BUILT |
| S-1 | BUILT |
| P0-B | BUILT |
| R-12 | BUILT |
| I-7 | BUILT |
| I-1a | BUILT |
| I-1b | BUILT |
| I-1c | BUILT |
| I-1d | BUILT |
| P0-C | BUILT |
| P0-D1 | BUILT |
| P0-D2 | BUILT |
| P0-D3 | BUILT |
| P0-D4 | BUILT |
| R-7 | BUILT |
| R-1 | BUILT |
| R-2 | BUILT |
| R-3 | BUILT |
| D-1 | BUILT |
| D-2 | BUILT |
| D-3 | BUILT |
| M-4 | BUILT |
| S-8 | BUILT |
| S-7 | BUILT |
| D-5 | BUILT |
| D-6 | BUILT |
| SE-2 | BUILT |
| SE-5 | BUILT |
| SE-6 | BUILT |
| SE-7 | BUILT |
| R-8 | BUILT |
| R-9 | BUILT |
| R-10 | BUILT |
| R-13 | BUILT |
| SE-3 | BUILT |
| SE-4 | BUILT |
| D-4 | BUILT |
| D-8 | BUILT |
| D-9 | BUILT |
| D-10 | BUILT |
| S-5 | BUILT |
| S-6 | BUILT |
| S-10 | BUILT |
| S-11 | BUILT |
| I-2 | BUILT |
| I-3 | BUILT |
| R-11 | BUILT |
| I-4 | BUILT |
| I-5 | BUILT |
| S-14 | BUILT |
| S-15 | BUILT |
| R-14 | BUILT |
| M-5 | BUILT |
| M-6 | BUILT |
| M-7 | BUILT |
| M-L4-0 | BUILT |
| M-L4-3 | BUILT |
| M-8 | BUILT |
| M-10 | BUILT |
| M-11 | BUILT |
| SE-1 | BUILT |
| SE-8 | BUILT |
| SE-9 | BUILT |
| P23-S1 | BUILT |
| P23-S5 | BUILT |
| P23-S6 | BUILT |
| P23-S7 | BUILT |
| P23-SE1 | BUILT |
| P23-SE2 | BUILT |
| P23-SE3 | BUILT |
| P23-SE5 | BUILT |
| P23-D1 | BUILT |
| P23-D2 | BUILT |
| FE-1 | BUILT |
| FE-2 | BUILT |
| FE-3 | BUILT |
| FE-4 | BUILT |
| FE-5 | BUILT |

## Deferred (blocks nothing)
| ID | Status |
|---|---|
| I-6 | DEFERRED |
| M-13 | DEFERRED |
| DR-2 | DEFERRED |
| SDE-1 | DEFERRED |
| SDE-3 | DEFERRED |
| SDE-7 | DEFERRED |
| SDE-9 | DEFERRED |
| SDE-11 | DEFERRED |
| RC-1 | DEFERRED |
| RC-2 | DEFERRED |
| RC-3 | DEFERRED |
| RC-4 | DEFERRED |
| RC-5 | DEFERRED |
| RC-6 | DEFERRED |
| RC-7 | DEFERRED |
| RC-8 | DEFERRED |
| RC-9 | DEFERRED |
| RC-10 | DEFERRED |
| H-1 | DEFERRED |
| H-2 | DEFERRED |
| H-3 | DEFERRED |
| H-4 | DEFERRED |
| H-5 | DEFERRED |
| H-6 | DEFERRED |
| H-7 | DEFERRED |
| H-8 | DEFERRED |
| H-9 | DEFERRED |
| H-10 | DEFERRED |
