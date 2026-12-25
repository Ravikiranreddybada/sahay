# Feature status

Status date: 2026-12-25. **Works** = in the code and covered by a test. **Planned** = not built.

| Service | Works | Planned |
|---|---|---|
| Conversational AI | Chat with sources that open the exact passage, confirmations, streaming steps, copy and read aloud | A hand-off to a person from the website chat |
| Appointments | Find, book, list, move, cancel in normal words (English, Hinglish, Hindi); one slot, one person | Real calendar systems |
| Doctor finder | Search by specialty in the organisation | Search by language, insurance or distance |
| Medical knowledge | 10 MedlinePlus topics plus each organisation's documents, with sources | WHO, DailyMed, ICMR and PubMed collections |
| Documents | Upload a report or prescription, check each row, save (family app) | Upload inside an organisation's assistant |
| Medicines | List, recorded interactions, refill request | Sending a refill to a pharmacy system |
| Billing and insurance | Claim status, pending documents, network hospitals | Eligibility checks with a payer |
| Languages | English, Hindi and Hinglish in the family app; browser voice input | Telugu and other languages; Hindi website |
| Hand-off | A recorded care request with a ticket number | Staffed desk, live chat, CRM sync |
| Analytics | Live numbers from your own chat, and a labelled synthetic sample | Satisfaction scores, access gap by specialty |
| Integrations | MCP (5 servers and an outside gateway), FHIR R4 import and export, OpenID Connect, OpenTelemetry | EHR, CRM, contact centre, payment systems |
| WhatsApp | Adapter for the Cloud API, and a simulator in the demo | Live number |
| Safety | Emergency rules, confirmation, grounding check, consent, erasure | Clinical review of content and rules |
| Admin console | Brand, agents, reports, connections, knowledge search, documents that open, queue with a filter, analytics; each view has its own address | none |
| Client workspace (built, switched off in the public demo) | Staff accounts and roles, own AI key, own documents, hospital records (FHIR R4, read only), medicine source, limits and usage. Tested with made-up services only | A first real client, ABDM |
| Reports | One standard format for each organisation: letterhead, patient box, report number, tables, sign-off line, A4 print in English and Hindi ([format](report-format.md)). An expiring link by e-mail | Electronic signature, stored copies |
| Work reports (live clients) | Week or month in numbers, CSV, print, by schedule, link by e-mail | More periods |
| E-mail (live clients) | Invitations, report links and alerts through Resend, sealed queue, tries again. **Tested with a stand-in; nothing was really sent** | A verified sender address |
| Staff apps (live clients) | Slack, Gmail and Google Calendar over MCP; each person signs in; each send needs a yes; saved questions on a schedule. **Tested with stand-ins only** | Notion, CRM, more apps |
| Website chat (live clients) | One line of code, approved documents only, saved websites only, limit for each day | Own colours for the button |
| Webhooks and staff alerts (live clients) | Signed messages with an id and a time, tries again, test button; each staff member chooses e-mail alerts. **Tested with stand-ins only** | Alerts in Slack |
| Voice calls | none | Phone agent |

## What we do not claim

- E-mail, Slack, Gmail, Calendar and webhooks were tested in a browser or by tests with stand-ins. No real service was used.
- The second search, two-query search, specialists and judge are off. They were not measured with a real model.
- The visitor phrases were written by the author's coding agent after it read the rules. They are a development set. An outside person has not written one yet.
- 100,000 daily users is a design target. On our load test, 129 turns a second were served when 150 were offered, with no model. The free model tier allows 15 calls a minute.
- PostgreSQL row-level security locks every client table on a database for real clients (`python -m sahay.store.lock`), and the API does not start without it.
  The public demo does not use it: there the organisations are separated in the application only.
- Answers are not streamed word by word. The words appear after the source check, so nobody reads a sentence that the check then removes. The steps stream.
  Each trace also shows the wait before the engine starts. The network time to the browser is not in it.
- No clinical validation. No HIPAA, ISO or SOC certificate.
- No customers. The site shows no logos, quotes or savings numbers.
- The demo has no staff. A care request is stored, and nobody answers it.
