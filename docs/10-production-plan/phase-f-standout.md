# Phase F: Standout features

New features chosen on 2026-12-11. Status of each item: [tracker.md](tracker.md). Flaws in what exists are in
[phase-e-next-level.md](phase-e-next-level.md).

**Resume rule:** `BUILT` means the code is wired in. A number (accuracy, block rate, latency, cost, testers)
goes on the resume only after the measuring run, with its date.

## Before this phase
1. Test, commit and deploy the Phase E safety and access fixes already marked `BUILT`.
2. E1-2 and E1-6 (per-visitor demo data, spend cap). New features add model cost and more ways in.
3. E3-1 (real-model eval baseline). F-1, F-3 and F-12 report against it.

## F1 Headline features
| ID | Feature | Build | Starts from | Proof to collect | Size |
|---|---|---|---|---|---|
| F-1 | Prescription and lab report photos to records | Vision extraction into a fixed schema (medicine, strength, frequency; test, value, unit, range, date). Unsure fields stay blank. User edits and confirms each row, then it is saved and the medicine safety check runs | `health/intake.py` (draft then confirm, optional OCR endpoint; saves text only), `llm/gemini_llm.py` (text only), `Health.tsx` upload | Field accuracy on a labelled set of synthetic images | M |
| F-2 | MCP server for outside clients | Gateway with OAuth 2.1 and PKCE. User comes from the token, never from an argument. Scopes per server, rate limit, access audit, revoke screen. **First version is read-only**, because an outside client cannot be trusted to ask for confirmation | `mcp_servers/servers.py`, `BearerAuth` (one shared service token today) | Working connection from Claude Desktop; test that one user cannot read another | M |
| F-3 | Red-team report | Attack set by category: prompt injection, poisoned document or tool output, other users' data, unconfirmed write, unsafe medical advice. Script reports blocked and missed per category | `evals/golden_v2_redteam.yaml`, `safety/injection.py`, `safety/guardrail.py` | Block rate per category, misses listed, rules and real model separately | M |
| F-4 | Feedback to eval loop | Ops review queue for low ratings. An approved item, with personal data removed, becomes an eval case that runs in the gate | `POST /v1/feedback`, `evals/feedback_drafts.py` | Number of cases added from feedback and defects they caught | S |
| F-5 | Demo video and architecture diagram | Two-minute walkthrough of F-1, F-2 and emergency triage; diagram in the README | `docs/09-interview/demo-script.md` | The link on the resume | S |

## F2 Everyday usefulness
| ID | Feature | Build | Starts from | Size |
|---|---|---|---|---|
| F-6 | Medicine dose and refill reminders | Schedule from a confirmed medicine, taken or skipped log, refill date. In-app first. Created only after confirmation; included in erasure and export | `channels/reminders.py` (vaccines only), `channels/outbox.py` | M |
| F-7 | Memory across chats | Preferences and confirmed facts, with a screen to view and delete them. Never lowers urgency in triage. Included in erasure and export | New store | M |
| F-8 | Voice in Indian languages | Record in chat, transcribe on the server, show the text before sending, play the reply. Replaces E2-6 | `/v1/media/transcriptions` and `/v1/media/synthesize` (no screen calls them), `llm/stt_adapter.py` | M |
| F-9 | Installable app | Web manifest, service worker, offline emergency numbers, push for F-6 | `web/` (no manifest today) | S |
| F-10 | Shareable doctor brief | PDF and an expiring, revocable link; every open is audited | `get_visit_brief` | S |

## F3 Proof
| ID | Feature | Build | Starts from | Size |
|---|---|---|---|---|
| F-11 | Public metrics page | Quality, latency and cost per conversation, each with date and source. Measured values only | `web/components/Evals.tsx`, E4-1, E4-2 | S |
| F-12 | Model comparison write-up | Same cases across models: quality, speed, cost, and the choice made | `evals/bakeoff.py` | S |
| F-13 | Outside testers | 10 to 20 people on sample data only; record what changed because of them | Onboarding (E2-1) | M |

## F4 Optional, only for health-tech roles
| ID | Feature | Build | Size |
|---|---|---|---|
| F-14 | FHIR and ABDM | FHIR R4 export and import first, then the ABDM sandbox | L |

Size: S about a day, M a few days, L a week or more. These are estimates, not measured.

## Order
1. F-4 and F-3. They check what is built after them.
2. F-1.
3. F-2.
4. F-5, F-11, F-12.
5. F-6, F-9, F-10, then F-7 and F-8.
6. F-13. F-14 only if wanted.

## Needs the owner
| Need | For |
|---|---|
| Gemini or Anthropic key and a spend limit | F-1, F-3, F-12 |
| A speech-to-text service (may cost money) | F-8 |
| Recording the video, finding testers | F-5, F-13 |
| ABDM sandbox registration | F-14 |
