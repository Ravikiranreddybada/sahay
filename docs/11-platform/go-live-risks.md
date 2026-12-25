# What fails first with real clients

Status date: 2026-12-25. Worst first. "Measured" gives the source; the other rows come from reading the code and the setup.

| # | Fails | Type | Evidence | What fixes it |
|---|---|---|---|---|
| 1 | Use with real patients | Legal, safety | No clinical review. Consent, privacy, CDSCO and cross-border decisions are open ([deferred](../10-production-plan/deferred.md)) | Owner, a doctor and a lawyer |
| 2 | The server | Stack | One free Render instance, 512 MB, one worker, sleeps when idle. No live hosting, own database or key store ([operations](operations.md)) | Paid hosting in the approved region |
| 3 | Gemini free tier | Stack | Measured: 30 of 187 calls gave HTTP 503 in one run, then the daily limit was reached | A paid key for each client |
| 4 | Answer quality with a real model | AI | Measured 2026-12-17: Gemini 62 of 78 golden cases, below the gate. Not run again since | Paid key, full run, fix, run again |
| 5 | Document search | Data, design | Measured: recall@5 is 0.58 with hashed words, 0.93 with Gemini embeddings (the demo), 0.94 with bge-m3 and a reranker | A server for the embedding model, for client text (it must not go to Google) |
| 6 | Indian medicine names | Data | 17 brands and 7 interactions. openFDA is US data; DrugBank lists no India region. Most brands become "unknown" | A licensed Indian medicine source |
| 7 | Offline fallback | Fallback | 78 of 78 is on our own test set only. It matches words and topics, so new wording can miss | Use it as a safe reply, not as the product |
| 8 | Live insurer and clinic reports | Feature | A live client has no source for claims or vaccines. The report now says so | A claims API and a vaccine source |
| 9 | Live booking | Feature | A live client can read appointments but not book | A write link to the hospital calendar |
| 10 | Hand-off to a person | Feature | A request is stored; nobody is on duty. WhatsApp is a simulator | Staff desk, a real number |
| 11 | Nobody sees a fault | Design | Alert rules are written, never loaded or fired | Load them and send one test alert |
| 12 | Many clients at once | Design | No load test with the organisation features. The older test held 50 turns/s; a 150/s burst reached 129 | Load test on the real hosting |
| 13 | E-mail, Slack, Gmail and Calendar | Outside service | Tested with stand-ins only. Google asks for a review of an app that reads Gmail (or a Workspace of the client, internal use) | Real accounts, a verified sender domain, one full try for each app |
| 14 | Website chat | Cost, misuse | A script can use the public key outside a browser. The limits for each address, client and day stop a big bill, not a full chat. The website has its own share of places, so patients can still ask, but it uses the same daily AI limit (tokens and cost) | Choose a small daily number first; add a bot check if it happens |
| 15 | Lost password | Feature | The demo has no password reset | Use the sign-in provider in live |

All patient data in the demo is synthetic, so no result here proves quality on real records.
