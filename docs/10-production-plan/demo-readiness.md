# Demo readiness follow-up

## Visitor findings from 2026-12-14

| Finding | Change | Remaining |
|---|---|---|
| A1 Landing promises | The landing page leads with medicines, lab records and emergency guidance. Demo examples use synthetic records. Reordering, delivery and proactive refill promises were removed. | Real pharmacy, insurer and lab integrations require partners and access. |
| A2 Booking confirmation | The care tool reads the selected slot and signed-in patient's name before asking for confirmation. The prompt includes the doctor, date, time in IST, appointment mode and fee. The booking is still scoped to the account holder and requires approval. | Real appointments require a provider integration. |
| A3–A4 Emergency guidance | Chat, the consent notice and offline instructions all identify 112. The UI makes no claim that a clinician was notified. A ticket records the care request. | Staff coverage and an independent emergency evaluation need people. |
| A5 Medicine relevance | An unspecified BP medicine triggers a request for its exact name. Recognised personal medicine-combination questions use deterministic, consent-scoped checks. The patient source panel shows source categories without a blanket verification label. | Broader medicine coverage, clinician review and Gemini evidence. |
| A6–A8 Chat accuracy | The common “Where is my order?” question uses the newest scoped order directly and skips model generation. Citations sit after the answer. Report access failures and unavailable blood group information get different explanations. | Other model-backed turns may still need fallback. Production latency and accuracy require separate measurement. |
| A9 Consent | Chat looks up acceptance on entry. Backend acceptance is still enforced for ordinary messages and emergency guidance remains available. The notice number change creates a new wording version. | Localised legal notice and review. |
| A10 Language | Localised English, Hindi and Hinglish chrome covers suggestion labels, source labels and the main Health view. Demo suggestions disclose that they send the sample prompt in English. | Some secondary Health controls, API text and conversation replies remain English. |
| A11–A13 Patient and demo views | Patients see sources and feedback. Operations has diagnostics. Signed-up members have their own account name and see a WhatsApp availability message. The separate synthetic persona flow retains the simulator. | Real WhatsApp messaging requires Meta provisioning. |
| A14 Cold start | Page entry triggers readiness as before. Startup now times out even if a readiness request hangs, cancels on navigation and avoids developer instructions in proxy errors. | Free Render idle suspension remains. No new cold-start latency claim. |

## Second browser pass

- Health discards late responses for previous family selections, reports export failures, and clears the visible chat after the server processes history erasure.
- Health, WhatsApp and Operations tables keep horizontal scrolling inside keyboard-accessible regions. Mobile navigation and answer sources support Escape and return focus to the opener. The voice-language selector is available on phones. Eval tabs show only the selected report, and inactive tabs use a darker label.
- A visit-brief URL without a complete token shows instructions without making a request. Long share URLs and extracted document text wrap inside the page. Upload copy explains that extracted text is stored as a draft before confirmation.
- Sidebar tabs enable after the account session loads so a click immediately after sign-up opens the selected screen. Account pages describe available records and sharing features.
- Browser checks used disposable synthetic data. The voice test uses a simulated microphone and transcription response. Photo extraction with a real provider and delivery to a real WhatsApp number require configured services. Screenshots support visual inspection. There is no committed screenshot baseline.

## Consultation and WhatsApp follow-up (2026-12-17)

- **Consultation.** Fresh SQLite and live Neon both offered three Bangalore dermatologist slots. The December 15 failure did not recur in the targeted pre-change run. The old classifier described live data as personal records or actions, so a request for current availability could go to policy retrieval. It also depended on the planner to choose the free-slot search and the answer model to include an ID. Explicit specialty-and-city searches now use the live slot tool and render its IDs. An explicit booking ID loads the account holder's preview and still requires approval.
- **New booking versus rescheduling.** During Gemini red-teaming, a question about moving an existing visit generated a confirmation for a new consultation. The graph now requires a clear choice of a single slot for a new booking before it can show and act on that confirmation. The slot reply explains how to make that choice.
- **WhatsApp.** ORD-1043 is a packed order in the Ananya seed and is copied per visitor. A read-only Neon check found it. Both stores look up the order by the ID and channel-linked account. On December 17 the live trace shows Gemini read the right order with `get_order_status`, then asked for approval in prose. No cancellation was pending, so the simulator had no confirmation button. Explicit cancellations now use the ID from the current message and enter the existing one-time-code flow. The December 15 “order not found” wording did not recur in this run.
- **Visitor isolation check.** The first post-fix live run found a second order-answer problem. The other visitor's order was still packed, but Gemini wrapped the valid tool citation in square brackets in the structured citation field. The verifier rejected the spelling and rejected the second draft without any citation. The answer schema now normalizes the bracketed form before the same source integrity check.
- **Demo account forms.** The first live run also reached signup before its JavaScript was ready. The browser used the form's default GET navigation and put synthetic credentials in the URL. Signup and login now use POST and keep their fields and submit buttons disabled until the client is ready.
- **Final checks on `70158ca`.** Vercel and Render deployed. The live demo spec returned 13 passed, 0 failed and 1 skipped (the operations reply needs the live `OPS_KEY`). The standalone live form checks both passed and a real Chromium session answered a rescheduling question without a new booking prompt. Local Chromium passed all 14 demo cases and all 3 account checks. The backend import, web build and all 516 backend tests passed. The backend suite used disposable PostgreSQL and Redis for integration tests.

The live operations-reply case also passed on December 17 in a separate Chromium run using the configured key.

The Gemini golden follow-up covers booking language such as “I want to book a dermatologist in Bangalore,” cashless
hospital searches by city, and vaccine reminder lists. These requests use the corresponding scoped tools directly.
Medication lists and visit briefs keep the drug-database flags and questions from their records. Confirmed vaccine
reminder replies indicate when delivery is simulated or needs a WhatsApp template. Small-talk refusals carry the
structured abstention flag.
An explicit cancellation command also keeps its own order ID and confirmation when it follows an introductory sentence.

On `46089bb`, the full live demo spec passed all 14 tests, including the operations reply with the configured key. A
separate check in the same Chromium run passed for consultation slots, cashless hospital search, medicine interaction
flags, and cancellation after an introductory sentence. The backend import and web build passed, as did all 526
backend tests with disposable PostgreSQL and Redis.

## Dependencies for a real-user pilot

- **Accounts and data.** As of 2026-12-15 the live API stores data in Neon PostgreSQL (accounts made on the earlier SQLite instance were not migrated). Since the same day it also uses Upstash Redis for rate limits and the model-call budget. Email verification and password reset require a verified sender or configured identity provider. Turnstile needs site and secret keys. Phone OTP needs a provider account and real receipt testing.
- **Clinical and model evidence.** A held-out triage author who has never seen the rules, a clinician and a licensed medicine dataset. Provider-backed evals need sufficient quota on the configured Gemini model.
- **Delivery and support.** A real Meta number and app, an always-on service for delivery, VAPID keys and a device for push, and named staff to answer care requests. Ops monitoring requires a Sentry DSN and uptime monitor.
- **Pilot and deployment.** Outside testers, real integration partners, ABDM sandbox registration if chosen, and credentials and spend approval for AWS. Use sample data to show the workflow until those dependencies are in place.
## Dependency audit

The API lock uses LangSmith 0.16.12, LangGraph SDK 0.4.16 and LangGraph's Postgres checkpointer 3.3.0. These releases replace `orjson` with `meteorjson`. The strict scan found no known vulnerabilities in the updated API lock. The audit gate remains enabled. The separate model-serving lock was outside this API update.

India's 112 guidance is from the [Ministry of Home Affairs](https://www.mha.gov.in/emergency-response-support-system-erss). The dependency change and original advisory are documented in the [LangSmith changelog](https://github.com/langchain-ai/langsmith-python/blob/main/CHANGELOG.md) and [OSV](https://osv.dev/vulnerability/PYSEC-2026-4403).
