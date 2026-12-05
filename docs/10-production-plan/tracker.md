# Tracker

Rules: [agent-protocol.md](agent-protocol.md). `TODO` -> `BUILT` (written and wired, **not** a test or approval claim), or `SKIPPED` with a reason.
`DEFERRED` rows block nothing ([deferred.md](deferred.md)). History up to 2026-11-28: [archive/tracker-2026-11-28.md](archive/tracker-2026-11-28.md).

## Summary (2026-11-29)
| Group | TODO | BUILT | DEFERRED |
|---|---:|---:|---:|
| A Core | 0 | 20 | 0 |
| B Models | 0 | 13 | 0 |
| C Platform | 0 | 11 | 0 |
| D Features | 0 | 8 | 0 |
| Already built | 0 | 78 | 0 |
| No build work | 0 | 0 | 8 |
| **Total work items** | **0** | **130** | **8** |

Runtime checks (RC) and decisions (H) are listed at the bottom and not counted.

## Phase A — Core
| ID | Title | Batch | Status | Note |
|---|---|---|---|---|
| P0-D5 | Outbox store and worker on pool | A1 | BUILT | `PostgresOutbox` on the async pool |
| P0-D6 | Domain store on pool | A1 | BUILT | sync tool calls bridge to the pool's event loop |
| P0-D7 | Remove thread locks; readyz uses pool | A1 | BUILT | SQLite stores keep their locks; one lock-like guard starts a standalone store's private pool |
| R-4 | Send timeout under lease | A2 | BUILT | 80% of `outbox_lease_s`; Meta does not dedupe on the key |
| R-5 | Outbox dead state | A2 | BUILT | migration 017, ops list, `sahay_outbox_dead_total` |
| R-6 | Lost lease cancels handler | A2 | BUILT | reply fenced on lease ownership |
| P23-R1 | Worker loop isolation | A2 | BUILT | inbound, outbound, reminders, retention, erasure |
| P23-R2 | Idempotent reply on re-run | A2 | BUILT | outbox `dedupe_key` |
| P23-R3 | At-least-once documented and keyed | A2 | BUILT | `reliability-and-degradation.md` |
| P23-SE6 | Feature flags | A3 | BUILT | `retention`, `disclaimer_gate`; both off |
| D-7 | Retention job, off by default | A3 | BUILT | no time expiry for conversation checkpoints |
| S-2 | Complete erasure and export | A3 | BUILT | OIDC tokens need `auth_time`; backups not covered |
| S-3 | Access audit | A3 | BUILT | migration 013 |
| S-4 | Consent grant and revoke | A3 | BUILT | migration 014; fake OTP sender only; API, no web screen |
| S-17 | Own consent and disclaimer | A3 | BUILT | migration 018; flag off, draft wording |
| P0-E | Interaction coverage unknown + source interface | A4 | BUILT | curated demo source only |
| M-3 | Pin sampling parameters | A4 | BUILT | Gemini, vLLM, offline. Anthropic not pinned: installed SDK's API version rejects `temperature` |
| S-9 | IP rate limit, trusted proxy | A4 | BUILT | WAF rate rule already existed; `render.yaml` sets no proxy range |
| P23-S3 | WhatsApp ownership and write confirm | A4 | BUILT | migration 019; existing Postgres users must link; API, no web screen for the code |
| P23-SE4 | Cursor pagination | A4 | BUILT | `before=` and `X-Next-Cursor` |

## Phase B — Models
| ID | Title | Batch | Status | Note |
|---|---|---|---|---|
| ML-0 | Install serving and training libraries | B0 | BUILT | isolated `.venv-serve` and `.venv-ml`; frozen locks |
| M-L4-2 | Serve local LLM with vLLM | B1 | BUILT | opt-in compose profile, 45% GPU cap, OpenAI contract |
| M-1 | Serve embedder | B1 | BUILT | model server `/embed` contract |
| M-2 | Serve reranker | B1 | BUILT | model server `/rerank` contract |
| S-13 | Guardrail model server | B1 | BUILT | conservative `/classify` contract; app remains fail-closed; run check 2026-12-05: keyword pattern only |
| M-16 | Normalizer model server | B1 | BUILT | IndicTrans-compatible `/normalize` contract; run check 2026-12-05: returns input unchanged, not translating |
| M-L4-1 | Wire pgvector index | B2 | BUILT | off by default (`SAHAY_SHARED_INDEX_ENABLED`): found 2026-12-05 that enabling it breaks chat (async `search`, no `chunks`); needs rework |
| M-L4-5 | Publish index artifact | B2 | BUILT | content-addressed artifacts and database version metadata |
| M-14 | Speech-to-text server and wiring | B2 | BUILT | authenticated upload route, adapter, opt-in STT server; run check 2026-12-05: CPU only; GPU lacks libcublas |
| M-15 | Text-to-speech server and wiring | B2 | BUILT | authenticated synthesis route, adapter, opt-in TTS server; run check 2026-12-05: not run; gTTS sends text to Google |
| ML-1 | Synthetic training dataset | B3 | BUILT | English, Hinglish and Devanagari train/dev data generator |
| M-12 | Hinglish augmentation run | B3 | BUILT | own-made lexicon and generated augmentation artifact |
| M-L4-4 | Train and load encoder classifier | B3 | BUILT | synthetic-dataset trainer and configured classifier loading; accuracy not measured |

## Phase C — Platform
| ID | Title | Batch | Status | Note |
|---|---|---|---|---|
| I-1e | KMS and secret rotation | C1 | BUILT | KMS encryption and optional managed MCP secret rotation |
| I-1f | Security services and logging | C1 | BUILT | CloudTrail, GuardDuty, Security Hub, Config, WAF/ALB/VPC logs |
| I-1g | RDS Proxy, paging, dashboards, budgets | C1 | BUILT | TLS proxy, managed paging topic, dashboard, budget and alarms |
| S-12 | Internal TLS and token rotation | C1 | BUILT | Optional internal ALB TLS and current/previous token overlap |
| D-11 | Remove unused trace S3/SQS | C1 | BUILT | Trace infrastructure removed from deployment design |
| P0-F | Build, scan, sign, push, deploy workflow | C2 | BUILT | OIDC build, Trivy, cosign, ECS deploy, SHA meta comparison |
| SDE-5 | CD workflow with rollback | C2 | BUILT | Staging promotion, optional-off eval gate, rollback action |
| SDE-4 | Apply-ready staging config and guide | C2 | BUILT | Staging tfvars example and single-apply guide |
| DR-1 | DR runbook | C3 | BUILT | Snapshot restoration and database failover procedure |
| DR-3 | App-tier failover runbook | C3 | BUILT | Single-region downtime choice and recovery steps |
| SDE-6 | PgBouncer, partition notes, EXPLAIN script | C3 | BUILT | Compose pooler, operations notes, deferred manual EXPLAIN |

## Phase D — Features
| ID | Title | Batch | Status | Note |
|---|---|---|---|---|
| M-9 | Document intake with confirmation | D1 | BUILT | encrypted PDF draft and explicit confirmation endpoints |
| S-16 | Isolate untrusted content | D1 | BUILT | retrieved and OCR-derived context is delimited as untrusted data |
| SDE-10 | Queue-based reminders | D1 | BUILT | existing durable local/Postgres outbox is reminder dispatch queue with dedupe and attempts |
| P23-S8 | WhatsApp window and templates | D1 | BUILT | with live sending on and no template id, doses are skipped and left unclaimed so they send later (fixed 2026-12-05); without a provider token reminders are simulated |
| W-1 | De-identified export | D1 | BUILT | local de-identified sink disabled by default; feedback triage utility |
| SDE-2 | Java MCP server | D2 | SKIPPED | Java 21 and Maven are not installed locally, so the source is present but cannot be compiled here |
| SDE-8 | Cost per conversation | D2 | BUILT | trace token/price/cache-hit cost endpoint |
| SDE-12 | README for interviewers | D3 | BUILT | interviewer walkthrough and run guide |
| SDE-13 | DSA explanations | D3 | BUILT | RRF, BM25, Luhn/Verhoeff and bounded-loop notes |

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
