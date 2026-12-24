# Feature status

Status date: 2026-12-25. **Works** = in the code and covered by a test. **Planned** = not built.

| Service | Works | Planned |
|---|---|---|
| Conversational AI | Chat with sources, confirmations and streaming steps | Embeddable widget for other sites (the site blocks framing today) |
| Appointments | Find, book, list, move, cancel; one slot, one person | Real calendar systems |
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
| Admin console | Brand, agents, reports, connections, knowledge search, queue, analytics | none |
| Client workspace (built, not deployed) | Staff accounts and roles, own AI key, own documents, hospital records (FHIR R4, read only), medicine source, limits and usage. Tested with made-up services only | A first real client, ABDM |
| Reports | One standard format for each organisation: letterhead, patient box, report number, tables, sign-off line, A4 print in English and Hindi ([format](report-format.md)) | Electronic signature, stored copies, e-mail |
| Voice calls | none | Phone agent |

## What we do not claim

- No clinical validation. No HIPAA, ISO or SOC certificate.
- No customers. The site shows no logos, quotes or savings numbers.
- The demo has no staff. A care request is stored, and nobody answers it.
