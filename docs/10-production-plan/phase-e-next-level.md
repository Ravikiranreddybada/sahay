# Phase E: Next level

Audit of 2026-12-10: the resume points checked against the code, plus targeted probes. Current status of each item: [tracker.md](tracker.md).
Safety and privacy items are done only when a test covers them, which is stricter than the build-only rule.

The table rows describe the system as audited, before the fixes. The E0 and E1 fixes are on `main` since 2026-12-11.

## E0 Emergency safety
| ID | Flaw (evidence) | Build |
|---|---|---|
| E0-1 | Deterministic triage missed 12 of 20 urgent phrasings it was not written for: overdose, suicidal intent, snake bite, seizure, sudden severe headache, early waters, very low sugar, Hinglish chest pain, Telugu, Tamil | Widen the rules; add a second model-based check that can only raise urgency; keep rules working during LLM outage |
| E0-2 | 2 of 6 ordinary messages raised a false alarm ("stroke insurance claim", "heart attack last year, show my reports") | Context rules for history, insurance and report requests |
| E0-3 | Triage is only measured on cases written alongside the rules | Held-out emergency set written separately, per language, reported with misses |
| E0-4 | Telugu and Tamil are unsupported and nothing says so | Add them, or detect other scripts and show emergency numbers |

## E1 Privacy and access on the live demo
| ID | Flaw (evidence) | Build |
|---|---|---|
| E1-1 | By the code, anyone can get an ops session (`persona: "ops"`) and read every member's traces, including questions from signed-up users | Ops needs a secret; a public read-only view shows demo personas only |
| E1-2 | Demo personas are shared; one visitor's actions change what the next one sees | Per-visitor sandbox copy of demo data, reset on a timer |
| E1-3 | Log out does not invalidate a session: local tokens have no `jti` | Add `jti`; store revocations in Postgres when there is no Redis |
| E1-4 | No way to delete an account: erasure leaves name, email and password hash | Delete-account action across every store |
| E1-5 | No email verification or password reset | Both, with a free-tier mail provider |
| E1-6 | Open sign-up plus a real model key invites cost abuse; limits and budgets live in process memory | Global daily spend cap, per-account quota in Postgres, bot check on sign-up |
| E1-7 | Retention is off on the demo (no flag set) | Turn on by environment setting; check the disclaimer gate the same way |
| E1-8 | The demo runs with `SAHAY_ENV=dev`, which also enables the fake OTP sender and dev-only loops; API docs are public | A separate `demo` mode with only what the demo needs |

## E2 Make it work for a real user
| ID | Flaw (evidence) | Build |
|---|---|---|
| E2-1 | A new account has no orders, claims, family or reports, so the app is empty | Onboarding with sample records, plus add family member and child |
| E2-2 | Document upload accepts PDF only | Photo upload with OCR, still draft then confirm |
| E2-3 | Family consent exists in the API with no screen | Request, verify, view and revoke in the Health tab |
| E2-4 | WhatsApp number linking exists in the API with no screen | Linking screen |
| E2-5 | Handoff says a specialist will follow up; resolving only stores a note the member never sees | Ops reply that reaches the member, ticket status, honest wording until then |
| E2-6 | Server speech-to-text and text-to-speech endpoints are unused; voice relies on the browser | Wire them or remove them |
| E2-7 | Free hosting sleeps, so the first visit is slow | Warm-up ping and a visible loading state |

## E3 AI quality
| ID | Flaw (evidence) | Build |
|---|---|---|
| E3-1 | The eval gate runs only on the offline rule engine, which was built against the same cases | Real-model eval run with recorded scores |
| E3-2 | Gemini `fast` and `smart` are the same model, so tiering does nothing on the demo | Set a stronger `smart` model |
| E3-3 | Retrieval uses hashed word features; the knowledge base is 11 documents, about 2,000 words | Neural embeddings and reranker, a larger KB, a labelled retrieval benchmark |
| E3-4 | The verifier checks patterns, so a wrong claim with no number or banned phrase passes | Add a model judge for faithfulness, calibrated on labelled answers |
| E3-5 | Medicine data is a small demo set (17 brands, 11 interactions) | Larger licensed or open dataset, clinician review |
| E3-6 | One agent, while the resume says multi-agent | Supervisor plus orders, claims, care and health-records agents, each with its own prompt and tools; adopt only if E3-1 scores hold |

## E4 Proof of the production claims
| ID | Flaw (evidence) | Build |
|---|---|---|
| E4-1 | 1 lakh DAU is a design; no load test result exists | Load test with the model stubbed, publish p95 and throughput |
| E4-2 | ₹2.3 per conversation is modelled | Measure from real traces |
| E4-3 | CI runs no web unit tests and no browser tests | Add both |
| E4-4 | Nightly CI fails without a model key | Add the key, or skip with a visible notice |
| E4-5 | Demo has no Redis, so shared limits, locks and cache are not exercised | Free-tier Redis |
| E4-6 | No error alerting or uptime check on the demo | Free-tier error tracking and uptime monitor |
| E4-7 | CD has never run; Terraform has never been applied | Needs money and approval |
| E4-8 | WhatsApp has no real number; delivery is at-least-once | Meta test number; dedupe on provider message id. Exactly-once delivery is not achievable |
| E4-9 | `_handlers.py` and `graph.py` are over 800 lines | Split while doing E3-6 |

## Order
1. E0 and E1. Real people can reach the demo today.
2. E3-1 to E3-3. A real-model baseline is needed before changing the agent.
3. E2.
4. E3-4 to E3-6.
5. E4.

## Needs the owner
| Need | For |
|---|---|
| Gemini or Anthropic key and a spend limit | E3-1, E3-4, E4-2, E4-4 |
| Mail, Redis and error-tracking free-tier accounts | E1-5, E4-5, E4-6 |
| Meta developer app and number | E4-8 |
| AWS spend approval | E4-7 |
| A clinician | E0-3 review, E3-5 |
