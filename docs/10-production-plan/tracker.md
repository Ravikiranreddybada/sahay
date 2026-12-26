# Tracker

Rules: [agent-protocol.md](agent-protocol.md). `TODO` -> `BUILT` (written and wired, **not** a test or approval claim), or `SKIPPED` with a reason.
Phases E and F are stricter (owner rule, 2026-12-11), and G follows the same rule: `BUILT` there means wired in, a passing test, and used in a real
browser if a user can see it. `BLOCKED` names the key, account or person needed.
`DEFERRED` rows block nothing ([deferred.md](deferred.md)). History up to 2026-11-28: [archive/tracker-2026-11-28.md](archive/tracker-2026-11-28.md).

## Summary (2026-12-25)
| Group | TODO | BUILT | BLOCKED | DEFERRED |
|---|---:|---:|---:|---:|
| A Core | 0 | 20 | 0 | 0 |
| B Models | 0 | 13 | 0 | 0 |
| C Platform | 0 | 11 | 0 | 0 |
| D Features | 0 | 8 | 0 | 0 |
| Already built | 0 | 78 | 0 | 0 |
| No build work | 0 | 0 | 0 | 8 |
| E Next level | 0 | 26 | 8 | 0 |
| F Standout | 0 | 10 | 4 | 0 |
| G Client platform (merged to `main`; live clients are off on the demo) | 0 | 19 | 3 | 0 |
| **Total work items** | **0** | **185** | **15** | **8** |

Runtime checks (RC) and decisions (H) are listed at the bottom and not counted.

## Visitor readiness follow-up (2026-12-14)

[Demo readiness follow-up](demo-readiness.md) tracks A1–A14, the second browser pass, and the remaining language and hosting
gaps. These findings are listed separately from the phase totals above.

The [21 December deployed demo audit](../07-debugging/deployed-demo-audit-2026-12-21.md) records the live browser
checklist, passing journeys, and open findings from a fresh visitor session.
The follow-up shares notice state across chat, retries a consent-rejected turn once, and publishes dated offline
evaluation reports with structured case results. The landing hero appears immediately, the metrics page includes the
recorded Gemini runs, and the app improves keyboard tabs, voice errors, and narrow chat layout. Demo email recovery is
`BLOCKED` until a verified sender and reset delivery are configured. Login now explains the available sign-in options.
The follow-up live Chromium suite finished with 31 passed and 1 skipped for the protected Operations reply. The
final font-priority rollout passed the consent, Operations and metrics checks again, plus the first order flow in WebKit.

## Where things stand (2026-12-11)
- **No `TODO` item is left.** Every phase E and F item is `BUILT` or `BLOCKED`; each blocked row says what unblocks it.
- Live demo (Vercel web, Render API) runs `main`. Since 2026-12-15 its database is **Neon PostgreSQL** (it no longer
  wipes on deploy). It also uses Upstash Redis (from 2026-12-15). It has no model server and no speech service, so voice there uses the browser. Checked
  2026-12-15: demo login, notice accept and one chat turn work, and the writes land in Neon.
- On 2026-12-17, paced Gemini Flash-Lite runs passed 62/78 golden and 21/24 held-out cases. The full red-team run blocked 40/40.
- The 2026-12-13 CI run failed on `orjson` advisories PYSEC-2026-4403 through 4406. The 2026-12-14 API lock update
  replaces `orjson` with `meteorjson` through supported releases of LangSmith, LangGraph SDK and the Postgres checkpointer.
  The updated lock passes the local strict dependency scan.
- The live ops key is in `~/.config/sahay/demo-ops-key` on the development machine (not in git).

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
| S-4 | Consent grant and revoke | A3 | BUILT | migration 014; fake OTP sender only; web screen under E2-3 |
| S-17 | Own consent and disclaimer | A3 | BUILT | migration 018; flag off, draft wording |
| P0-E | Interaction coverage unknown + source interface | A4 | BUILT | curated demo source only |
| M-3 | Pin sampling parameters | A4 | BUILT | Gemini, vLLM, offline. Anthropic not pinned: installed SDK's API version rejects `temperature` |
| S-9 | IP rate limit, trusted proxy | A4 | BUILT | WAF rate rule already existed; `render.yaml` sets no proxy range |
| P23-S3 | WhatsApp ownership and write confirm | A4 | BUILT | migration 019; existing Postgres users must link; web screen under E2-4 |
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
| P23-S8 | WhatsApp window and templates | D1 | BUILT | with live sending on and no template id, doses are skipped and left unclaimed so they send later (fixed 2026-12-05); without a provider token reminders are simulated. Confirmed vaccine reminder replies explain simulated or unavailable delivery |
| W-1 | De-identified export | D1 | BUILT | local de-identified sink disabled by default; feedback triage utility |
| SDE-2 | Java MCP server | D2 | SKIPPED | Java 21 and Maven are not installed locally, so the source is present but cannot be compiled here |
| SDE-8 | Cost per conversation | D2 | BUILT | trace token/price/cache-hit cost endpoint |
| SDE-12 | README for interviewers | D3 | BUILT | interviewer walkthrough and run guide |
| SDE-13 | DSA explanations | D3 | BUILT | RRF, BM25, Luhn/Verhoeff and bounded-loop notes |

## Phase E — Next level
| ID | Title | Batch | Status | Note |
|---|---|---|---|---|
| E0-1 | Wider deterministic emergency triage and raise-only model check | E0 | BUILT | `test_phase_e_safety.py`, browser. Model check: stub test, and on live Gemini it caught 3 of 3 probes the rules missed (2026-12-11) |
| E0-2 | History and paperwork false alarms | E0 | BUILT | only the literal heart attack / stroke match is excused, never when a present symptom word appears |
| E0-3 | Held-out emergency set written separately | E0 | BLOCKED | `evals/emergency_dev.yaml` is a development set: 28/28, but rules were edited with it in view (first rules: 6/28). A blind set needs an author who has not seen the rules, and review needs a clinician |
| E0-4 | Telugu, Tamil and other scripts | E0 | BUILT | Telugu/Tamil red flags; other scripts get a 112 notice; tests, browser |
| E1-1 | Operations access on the public demo | E1 | BUILT | read-only `viewer`, own activity only; `SAHAY_OPS_KEY` unlocks; tests, browser |
| E1-2 | Private copy of the demo data per visitor | E1 | BUILT | migration 023; tests, browser |
| E1-3 | Logout and deletion revoke sessions | E1 | BUILT | migration 022; fails closed; tests |
| E1-4 | Delete account | E1 | BUILT | kept if erasure is incomplete; uploads covered; tests, browser |
| E1-5 | Email verification and password reset | E1 | BLOCKED | needs a mail provider API key and a verified sender address |
| E1-6 | Cost-abuse limits | E1 | BLOCKED | daily call cap and per-visitor quota BUILT (tests). Bot check on sign-up needs Cloudflare Turnstile site and secret keys |
| E1-7 | Retention and disclaimer gate on the demo | E1 | BUILT | `render.yaml` flags; maintenance loop; gate used in browser |
| E1-8 | `demo` mode | E1 | BUILT | no API docs or fake OTP; strong secrets required; tests, browser |
| E2-1 | Onboarding with sample records and family | E2 | BUILT | Email demo account: sample records, add parent or child; tests, browser. Child doses are a sample schedule. The demo signup and login forms use POST and wait for hydration before allowing input or submission. Both forms passed Chromium checks with JavaScript disabled locally and on the live site. |
| E2-2 | Photo upload with OCR | E2 | BUILT | done as F-1 |
| E2-3 | Family consent screens | E2 | BUILT | view, withdraw, request with code, receipts; tests, browser (`demo-mode`, `consent-dev`). The public demo cannot send a code, so it offers view and withdraw only |
| E2-4 | WhatsApp linking screen | E2 | BUILT | link, list, unlink; demo uses a spare simulator number; tests, browser |
| E2-5 | Ops reply and ticket status | E2 | BUILT | ops replies, member sees status and replies under the chat; honest demo wording; tests, browser. Web only: no WhatsApp or email notification |
| E2-6 | Server voice wired or removed | E2 | BUILT | transcription wired through F-8; `/v1/media/synthesize` is kept (Phase B M-15) and has no screen |
| E2-7 | Warm-up and loading state | E2 | BUILT | readiness ping with a waking notice; browser test with a delayed API |
| E3-1 | Real-model eval baseline | E3 | BUILT | Qwen3-8B-AWQ: golden 50 %, gate failed; held-out 50 %. Gemini Flash-Lite, 2026-12-17: golden 62/78, below gate tolerances; held-out 21/24 (87.5 %, gate passed). The counterfactual stage saved 73/141 variants before reaching the daily free-tier cap; the complete Gemini counterfactual score is pending available quota. See [eval strategy](../06-evals/eval-strategy.md#gemini-flash-lite-baseline-2026-12-17). |
| E3-2 | Stronger smart model | E3 | BLOCKED | raises spend on the owner's Gemini key: needs a yes, and a key to eval it |
| E3-3 | Neural retrieval, larger KB, retrieval benchmark | E3 | BUILT | 20 docs, 81-question benchmark, recall@5 0.58 hashing / 0.94 bge-m3+reranker; tests, gates. Free demo stays on hashing (no model servers) |
| E3-4 | Faithfulness judge | E3 | BUILT | `SAHAY_FAITHFULNESS_JUDGE`, off by default; tests; calibrated on 30 pairs with local Qwen3-8B: 30/30 wrong caught, 2/30 correct rejected. Effect on golden answers and on Gemini not measured |
| E3-5 | Larger medicine data | E3 | BLOCKED | needs a dataset licence decision (DrugBank is paid; DDInter is non-commercial) and a clinician to review it |
| E3-6 | Supervisor and specialist agents | E3 | BUILT | behind `SAHAY_SPECIALISTS`, tested and compared on a local model; kept off: pass 51 to 54 %, counterfactual consistency 73 to 67 % |
| E4-1 | Load test | E4 | BUILT | one machine, offline engine: 4 workers + Postgres serve 50 turns/s at p95 119 ms, 129/s at a 150/s burst (load-testing.md). Soak, brownout and multi-host not run |
| E4-2 | Measured cost per conversation | E4 | BUILT | about ₹0.65 per 4-turn conversation from 10 live Gemini turns at list price (cost-model.md). Small sample; the demo key rate-limits |
| E4-3 | Web unit and browser tests in CI | E4 | BUILT | the web job runs both. The API lock upgrade removes the dependency that failed the December 13 scan. |
| E4-4 | Nightly CI without a key | E4 | BUILT | scheduled runs warn and skip, a manual run without the key fails; no real-model run has happened (needs the key) |
| E4-5 | Redis on the demo | E4 | BUILT | Upstash Redis live since 2026-12-15 with longer Render timeouts. The December 15 live run had 11 passed, 2 failed, 1 skipped after `bc42de8` normalized Neon order timestamps. The final December 17 `demo-mode` run on `46089bb` passed all 14 tests with the live `OPS_KEY`, including operations reply, consultation confirmation and the WhatsApp simulator. A separate follow-up check also passed. Both original failures passed locally on SQLite without Redis and live. The simulator had used a status lookup and asked in prose, so no cancellation was pending. Explicit slot searches, bookings and cancellations now use the scoped tools directly. The local backend suite passed all 526 tests with disposable PostgreSQL and Redis. See [diagnosis](demo-readiness.md#consultation-and-whatsapp-follow-up-2026-12-17). |
| E4-6 | Error tracking and uptime | E4 | BLOCKED | needs a Sentry DSN and an uptime-monitor account |
| E4-7 | CD and Terraform apply | E4 | BLOCKED | needs AWS spend approval and credentials |
| E4-8 | WhatsApp real number and dedupe | E4 | BLOCKED | dedupe by message id exists and is tested; a real number needs a Meta developer app |
| E4-9 | Split `_handlers.py` and `graph.py` | E4 | BUILT | routes by group in `api/*_routes.py`, runner in `agent/runner.py` (502 and 580 lines); same OpenAPI; suites pass |

## Phase F — Standout features
| ID | Title | Batch | Status | Note |
|---|---|---|---|---|
| F-1 | Photos to records | F1 | BUILT | rows edited then saved, medicine check runs; tests, browser. Accuracy on synthetic printed images with a local Qwen2.5-VL-7B (eval-strategy.md); Gemini accuracy not measured |
| F-2 | MCP server for outside clients | F1 | BUILT | read-only, OAuth 2.1 + PKCE, scopes, revoke screen; tests, browser, MCP SDK client. Checked on the live demo with the SDK client. Not yet tried from Claude Desktop (needs the owner's machine) |
| F-3 | Red-team report | F1 | BUILT | [Red-team report](../06-evals/red-team.md): rules only 40/40 and local Qwen3-8B 35/40. Gemini Flash-Lite completed 40/40 with zero misses and zero turn errors after the quota reset. The rescheduling question produced no new-booking prompt in the complete run. |
| F-4 | Feedback to eval loop | F1 | BUILT | review queue, approve to `evals/feedback_cases.yaml` via `--pull`; tests, browser. No case from real feedback yet |
| F-5 | Demo video and diagram | F1 | BLOCKED | README diagram and two-minute script written. A local captioned patient walkthrough was recorded on 2026-12-14. Full walkthrough still needs verified live photo extraction and outside-client capture. |
| F-6 | Medicine reminders | F2 | BUILT | Health tab: times chosen by the person, confirm step, taken/skipped, refill date; consent checked; in export and erasure; tests and browser. In-app only, nothing is sent |
| F-7 | Memory across chats | F2 | BUILT | notes the person adds and removes on the Health tab (not picked up from chat); used as preferences only; export, erasure; tests and browser |
| F-8 | Voice in Indian languages | F2 | BUILT | server transcription with a self-hosted service, text shown before sending, replies read by device voices; real run with Whisper small (synthetic speech, English and Hindi). The live demo has no speech service, so it keeps browser recognition |
| F-9 | Installable app | F2 | BLOCKED | install and offline emergency numbers built, tested, checked live. Push for reminders needs VAPID keys, an API that does not sleep (the free one does) and a real device to confirm delivery |
| F-10 | Shareable doctor brief | F2 | BUILT | expiring link (1 to 7 days), removable, every open audited, consent re-checked; PDF through the browser's print; tests and browser |
| F-11 | Public metrics page | F3 | BUILT | `/metrics`, linked from the landing footer, links each result to its public source document. Value and browser tests cover the evidence. |
| F-12 | Model comparison | F3 | BUILT | [Model comparison](../06-evals/model-comparison.md) includes Gemini Flash-Lite on the same 24 held-out cases. Paced run: 21/24, gate passed. |
| F-13 | Outside testers | F3 | BLOCKED | needs the owner to find 10 to 20 people |
| F-14 | FHIR and ABDM (optional) | F4 | BLOCKED | FHIR R4 export and reviewed import built, tested, used in a browser; export checked with fhir.resources (R4B). ABDM sandbox needs the owner's registration |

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

## Hiring-panel review follow-up

- OTLP export excludes free-text verifier diagnostics and caller-supplied thread IDs from new and stored traces. The regression check retains known verdict booleans and a failure count.
- The backend type check and offline evals pass locally against the runtime lock. GitHub Actions is the source for current remote job status.
- The README quickstart uses the runtime lock, explicit dev configuration, and the built-in sample stack. Public claims, screenshots, diagrams, and contribution instructions are linked from the README.
- Chat refresh restores saved server history using a thread pointer scoped to the selected account in the current browser tab. Incomplete turns are never automatically resubmitted. Sign-out and chat erasure remove the local pointer.
- Vercel marked the chat and contrast fixes current in production on `3172fdf`. Render auto-deployed the backend changes from `47c20fe`. The live browser showed the new emergency copy, saved transcript after reload, message-length validation, and updated helper-text color.
- External verification still needs a dedicated email and Google test account, a Meta app with a registered number and approved template, an authorized OTLP collector, and sufficient provider quota for a complete model run. Resets for demo passwords require a verified email and reset-delivery configuration. AWS deployment and repository license selection remain owner decisions.

## Phase G: Client platform

Plan: [phase-g-client-platform.md](phase-g-client-platform.md).

Evidence, 2026-12-25, on one Mac with the offline engine: 748 backend tests passed and 6 skipped (PostgreSQL 16 and Redis 7 were on);
the guided demo passed for four organisations on wide and narrow screens; `web/e2e-live/workspace.spec.ts` took one hospital from the
owner's invitation to a patient's answer, a refill closed by staff, and a second hospital that saw none of it.

Control pass, later on 2026-12-25, same Mac, offline engine: 734 backend tests passed and 22 were skipped (no PostgreSQL with pgvector and
no Redis in this run; Docker did not answer). 45 web unit tests and the evaluation gate passed. All browser specs passed, in dev and demo mode and for a
live client; two unstable tests were corrected and repeated. New: `web/e2e/controls.spec.ts` measures every visible control of 24 views at 390 and 1440 px
and clicks every button. Not run: `consent-dev` and `photo-records` (they need a one-time-code file and a vision model), real phones, Safari and Firefox.

| ID | Item | Status |
|---|---|---|
| G-1 | Report engine | BUILT |
| G-2 | Report screen | BUILT |
| G-3 | Connections screen | BUILT |
| G-4 | Demo walk | BUILT |
| G-5 | Organisation tables | BUILT |
| G-6 | Staff accounts | BUILT |
| G-7 | Database lock | BUILT |
| G-8 | Split demo and live | BLOCKED: code and tests are ready (`SAHAY_PLATFORM_LIVE`); the separate live deployment and database need a hosting budget |
| G-9 | Key vault | BUILT |
| G-10 | Connect screen | BUILT |
| G-11 | Provider per client | BUILT (tests use stand-ins for Gemini and Anthropic; no real client key was used) |
| G-12 | Fault isolation | BUILT |
| G-13 | Cache by setup | BUILT |
| G-14 | Connector contract | BUILT |
| G-15 | Hospital records (FHIR R4), read only | BUILT (tests and browser use a made-up FHIR server; no real hospital) |
| G-16 | Medicine data | BUILT (tests use stand-ins for DrugBank and openFDA; no real licence) |
| G-17 | ABDM (India) | BLOCKED: ABDM sandbox registration |
| G-18 | Live reports | BUILT |
| G-19 | Limits per client | BUILT |
| G-20 | Search per client | BUILT |
| G-21 | Load test | BUILT |
| G-22 | Live operations | BLOCKED: restore, full client delete and the usage page are built and tested, alert rules are written; always-on hosting, scheduled backups and alert delivery need a hosting budget |
| G-23 | E-mail: invitations, report links | BUILT (tests and browser); nothing was really sent (needs a Resend key) |
| G-24 | Staff apps over MCP: Slack, Gmail, Calendar | BUILT (tests; Gmail and Slack used in a browser, Calendar not); stand-ins only (needs OAuth apps) |
| G-25 | Work reports, schedules, staff questions | BUILT (tests and browser) |
| G-26 | Second search, two-query search, MCP documents and prompts | BUILT for MCP; the two search flags are off until a real model is measured |
| G-27 | Website chat, webhooks, staff alerts | BUILT (tests and browser). The security headers were checked over HTTP, and the new SQL on PostgreSQL 17 with the row lock (without the vector tables) |
