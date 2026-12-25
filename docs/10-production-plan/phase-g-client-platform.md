# Phase G: Client platform

Plan date: 2026-12-24. **Built on 2026-12-25. The code is in the public demo, with the live-client part switched off (`SAHAY_PLATFORM_LIVE` is not set). Neon has migrations up to 035.** 19 items are `BUILT`. G-8 and G-22 wait for a hosting budget, and G-17 waits for the ABDM registration. The table "Today" below shows the state before this phase. Decision record:
[ADR-0025](../05-decisions/ADR-0025-client-connections-and-reports.md). Status of each item: [tracker.md](tracker.md).

## Goal
One platform, two modes.

| | Demo mode | Live mode |
|---|---|---|
| Who | Any visitor. No login | A real healthcare client. Staff sign in |
| API keys | None needed. All defaults are on | The client adds its own keys |
| Data | Invented organisations, synthetic patients | The client's own data, in a separate database |
| Reports | Default template for each organisation type. The visitor can change it and see the result | The client's own templates |
| Can it save a secret? | **No.** The console has no login, so it must not collect keys | Yes, encrypted |

"API key" here means two things, and the plan covers both:
1. **AI model key**, for example Gemini or Anthropic. It decides which model writes the answers.
2. **Healthcare API key**, for example a hospital record system or a medicine database. It decides where the facts come from.

## What exists and what is missing

| Need | Today | Gap |
|---|---|---|
| Many organisations | Four, fixed in code (`tenancy/catalog.py`) | A real client cannot be added without a deploy |
| Client login | Demo console opens with no login. `verify_oidc` sets no organisation | Staff accounts, roles, organisation from sign-in |
| Choose agents and brand | Works, per visitor (`tenancy/settings.py`) | Live settings must not use this row: `purge_old` deletes it by age |
| Own AI key | One provider for the whole server (`llm/router.py`). Keys come from the environment | Provider per client |
| Own healthcare API | One server-wide hook for medicine data (`health/catalog.py`), cached for the process | Connection per client |
| Reports | `get_visit_brief` and its share page only | No template, no choice of sections, no other report type |
| Data separation | Checks in the application. No row-level security in `backend/migrations` | A second lock in the database |

## Rules that do not change
- Emergency rules, confirmation before a write, consent and source checks stay on for every client. No key or template can switch them off.
- No free-text prompt box for clients (ADR-0024).
- A secret never goes into a tool argument, graph state, trace, log, export or API response. Graph state is saved in checkpoints.
- When a client's AI key fails, use the offline engine and mark the answer as degraded.
  **Never** use Sahay's own key instead: that sends patient data to a provider the client did not choose.
- When a medicine API fails, the answer is "not known". It is never "safe".

## G1 Demo (do this first)
No client keys, no new services. This is what you show to healthcare people.

| ID | Item | Build | Done when | Size |
|---|---|---|---|---|
| G-1 | Report engine | New `backend/sahay/reports/`: section blocks in code, a template (sections, order, language, reader), one build function. Facts come from the existing tools through the hub, so consent still applies | Each organisation type gives its default report with zero keys | M |
| G-2 | Report screen | Console page "Reports": choose sections, order, language and reader; live preview; print page, saved as PDF by the browser. Choices go in the existing demo settings row | A change in the template changes the next report. "Undo" gives the default back | M |
| G-3 | Connections screen | New `backend/sahay/connections/catalog.py`: a fixed provider list with an honest state. Console page shows each one as "On, demo data". No key field in demo mode | The API refuses a secret from a demo session | S |
| G-4 | Demo walk | One short guided path per organisation: ask, book or check, report, connections, analytics. Clear text while the free server starts | All four paths pass in a real browser, on phone and desktop size, with no console error | M |

Default report for each type:

| Organisation | Default report | Sections |
|---|---|---|
| Hospital | Visit summary | Appointment, medicines, interactions on record, labs to discuss, questions |
| Clinic | Family visit summary | Appointment, medicines, vaccines due, questions |
| Diagnostics | Lab trend report | Results over time, range from the record, change, source |
| Insurance | Claim summary | Claim status, missing documents, next step |

Always present and locked: patient name, date, sources, safety note. An optional AI summary must pass the existing verifier.

## G2 Real clients
| ID | Item | Build | Done when | Size |
|---|---|---|---|---|
| G-5 | Organisation tables | Tables for organisations, live settings and report templates. One repository reads demo organisations from code and live ones from the database | A new client needs no deploy. Demo cleanup never touches a live row | M |
| G-6 | Staff accounts | Invite by email. Roles: owner (keys), admin (settings, templates), staff (requests, reports). Organisation comes from the membership table after sign-in, never from the request | Staff of A get "not found" for B. Only an owner can open keys | L |
| G-7 | Database lock | Row-level security on every table with client data; the organisation is set per transaction in `store/sql.py` and in the tool store | A query without an organisation returns no rows. Tested on PostgreSQL | L |
| G-8 | Split demo and live | Separate deployment and database for live. The live server starts with demo login off | A demo token does not work on live | S |

## G3 The client's own AI key
Release these together. G-11 without G-12 lets one bad key hurt every client.

| ID | Item | Build | Done when | Size |
|---|---|---|---|---|
| G-9 | Key vault | `org_connections` table: provider, sign-in type, encrypted secret, key version, last 4 characters, status, last test. Own encryption key with rotation (not `auth_secret`). Every change is audited | A key cannot be read back. Rotation works. A search of traces and logs finds no key | M |
| G-10 | Connect screen | Choose provider, paste key, press "Test", choose models, switch on, switch off, delete. The test uses no patient data | A wrong key shows a clear message and is not switched on | M |
| G-11 | Provider per client | `ModelRouter` picks the provider for each turn. Adapters take the key as an argument. A small, bounded client pool. Change every place that reads `router.mode` or `router.provider`: `judge.py`, `extract.py`, `urgency.py`, `runner.py`, `status_routes.py`, `ops_routes.py`, `factory.py`, `otel.py`. Client turns skip the platform call quota, the local model and shadow runs. Add prices for each offered model | Two clients use two providers at the same time | L |
| G-12 | Fault isolation | Today breakers and bulkheads are keyed by model; the retry budget and `DegradationController` are shared by all. Key all four by connection. A sign-in error is not retried and does not count as an outage | A bad key in client A changes nothing for client B | M |
| G-13 | Cache by setup | Add a setup version to the answer cache and to `single_flight`. Today both use only the organisation | After a provider change, no old answer is returned | S |

## G4 The client's own healthcare APIs
| ID | Item | Build | Done when | Size |
|---|---|---|---|---|
| G-14 | Connector contract | One interface: test, fetch, source, version, time. The hub passes an organisation reference; the tool server gets the secret itself, because tool servers can run on another machine. Time limit and breaker per connection. Client web addresses: HTTPS only, private networks blocked, no redirects to them | A dead client API does not stop the same tool for others | M |
| G-15 | Hospital records (FHIR R4), read only | Reuse `health/fhir.py`. Patient match is confirmed by staff, never guessed by name | A test FHIR server gives the facts for a chat answer and a report, with the source shown | L |
| G-16 | Medicine data | Replace the process-wide `interaction_source()` and `drug_catalog()` with a lookup per client | Client A and client B get facts from different sources. Failure gives "not known" | M |
| G-17 | ABDM (India) | Consent and record exchange | **Blocked:** needs your ABDM sandbox registration | L |
| G-18 | Live reports | Reports from connected data. Staff role check and an access record for each open | Each report names its source and time. Missing data is shown as missing | M |

First providers. Check the contract, price and region again before each build.

| Provider | Sign-in type | Note |
|---|---|---|
| Gemini, Anthropic | API key | Adapters exist |
| Hospital FHIR server | OAuth with a signed token ([SMART Backend Services](https://hl7.org/fhir/smart-app-launch/STU2/backend-services.html)) | Not a simple key. The hospital must register Sahay first |
| [DrugBank Clinical API](https://docs.drugbank.com/v1/) | API key | Has drug interactions. Licence needed from the client |
| [openFDA](https://open.fda.gov/apis/authentication/) | API key, optional | 120,000 requests a day with a key, 1,000 without. US data. Not an interaction checker |
| [ABDM](https://sandboxcms.abdm.gov.in/uploads/Building_HIP_System_API_Flow_M2_Documentation_d3949bd2_92987fa330.pdf) | Client ID and secret after approval | India |

The free RxNav interaction service closed in 2024 ([source note](clinical-data-sources.md)), so do not promise free interaction data.

## G5 Scale
Background: [scalability.md](../11-platform/scalability.md).

| ID | Item | Build | Done when | Size |
|---|---|---|---|---|
| G-19 | Limits per client | Rate, running turns, daily tokens and cost for each organisation, in Redis | One busy client gets "slow down"; others keep their speed | M |
| G-20 | Search per client | pgvector search with an organisation filter, in place of one memory index for each client. Document upload with review | Memory does not grow with the number of clients. No cross-client result | L |
| G-21 | Load test | Many clients at once, one noisy, one with a dead API | Dated numbers in [load-testing.md](../04-system-design/load-testing.md) | M |
| G-22 | Live operations | Always-on hosting, backups with a restore test, alerts, usage page for each client, full delete when a client leaves (keys too) | A restore and a client delete are both proven | L |

Known numbers (2026-12-11, offline engine, **before** organisations): 4 workers served 50 turns a second with p95 of 119 ms.
At 150 offered, they served 129 with p95 of 15 s. For many clients, see the dated G-21 results in [load-testing.md](../04-system-design/load-testing.md).

## G6 Connect and tell
Built 2026-12-25 on `feat/connectors-email`. All have tests, and `web/e2e-outside/outside.spec.ts` uses the pages in a real browser (Chromium, wide and phone). Every outside service there is a stand-in: no real e-mail, Slack, Google or Gemini was used. Google Calendar was not used in the browser.

| ID | Item | Where | State |
|---|---|---|---|
| G-23 | E-mail: invitations, report links | `channels/email.py`, `reports/links.py` | Tests pass; needs a Resend key |
| G-24 | Staff apps over MCP: Slack, Gmail, Calendar | `connections/app_*.py` | Tests pass; needs OAuth apps |
| G-25 | Work reports, schedules, staff questions | `reports/organisation.py`, `tenancy/jobs.py` | Tests pass |
| G-26 | Second search, two-query search, MCP documents ([ADR-0027](../05-decisions/ADR-0027-second-search-and-mcp-documents.md)) | `rag/fuse.py`, `mcp_gateway.py` | Tests pass; search flags off until measured |
| G-27 | Website chat, webhooks, staff alerts ([ADR-0028](../05-decisions/ADR-0028-website-chat-webhooks-and-alerts.md)) | `tenancy/widget.py`, `tenancy/events.py` | Tests pass |

Before any deploy of this branch: run the migrations up to 035 first. Without 035, deleting an account fails, because it also clears `staff_alerts`.

## Order
G1, then G2, then G3, then G4, then G5. Two exceptions: G-19 comes before the second live client, and G-22 before the first one.

- G1 has no dependency. It can go live alone.
- G3 needs G-5, G-6 and G-7. Do not store a real key before them.
- G4 needs G-9.

`BUILT` has the strict meaning of phases E and F: wired in, a passing test, and used in a real browser if a user can see it.

## Not in this phase
Writing into a hospital system, phone calls, payments, a marketplace for other developers' connectors, client-written prompts,
custom report code. A report goes out as an expiring link, never as an attachment.

## What only you can provide
| Need | For |
|---|---|
| Yes for each deploy and each Neon migration | Every release |
| Budget for always-on hosting | G-8, G-22 |
| Test keys for a second AI provider and one medicine API | G-11, G-16 |
| ABDM sandbox registration | G-17 |
| Resend key and a verified sender domain | G-23 and the alerts of G-27 |
| A Slack app and a Google OAuth client | G-24 |
| A paid Gemini key for one measured run | G-26 |
| Legal contract and privacy review | Before any real patient data |

Do not claim HIPAA, ISO or clinical approval. None exists.
