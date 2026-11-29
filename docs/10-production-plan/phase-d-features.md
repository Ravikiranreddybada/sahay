# Phase D — Features and portfolio

Rules: [agent-protocol.md](agent-protocol.md). Status: [tracker.md](tracker.md). All paths are under `backend/` unless noted.

## D1 — Product features
| ID | Build | Needs first | Files |
|---|---|---|---|
| M-9 | Prescription and lab PDF upload -> extraction -> **draft shown to the user** -> saved only after confirmation. Encrypted storage, size and type limits. | S-3 | new `sahay/health/intake.py`, `api/`, `web/` |
| S-16 | Wrap retrieved chunks and OCR text as data, not instructions, in the prompt. | M-9 for the OCR half | `rag/index.py`, `health/intake.py`, `agent/prompts/` |
| SDE-10 | Reminders through a durable queue (SQS adapter plus a local fake), dedup key = reminder id + due date, retry count stored. | R-4, R-5 | `channels/reminders.py` |
| P23-S8 | Outside the WhatsApp 24-hour window use a template id; proactive sending stays off until templates are configured. | R-4, R-5, SDE-10 | `channels/outbox.py`, `reminders.py` |
| W-1 | De-identified event export with a local sink; feedback triage script. Export off by default. | D-7 | new `sahay/obs/export.py` |

## D2 — Portfolio engineering
| ID | Build | Files |
|---|---|---|
| SDE-2 | One MCP server (orders or reminders) in Java 21 + Spring Boot with the same tool contract, idempotency key and auth as the Python one. Install first: `sudo apt-get install openjdk-21-jdk maven` (run it yourself; it needs your password). | new `mcp-java/` |
| SDE-8 | Cost per conversation computed from trace tokens, model prices, cache hits and tier mix. | new `sahay/obs/cost.py` |

## D3 — Write-ups (do last)
| ID | Build | Files |
|---|---|---|
| SDE-12 | README for interviewers with `## Sequence` and `## Trade-offs` sections and a run guide. Write "not measured" where there is no measured number. | new `docs/10-production-plan/interviewer-readme.md` |
| SDE-13 | Whiteboard explanations: RRF, BM25 inverted index, Luhn and Verhoeff, the bounded loop. | new `docs/10-production-plan/dsa-explanations.md` |

Before using any claim on a resume or in an interview, check it against [deferred.md](deferred.md): built is not the same as measured.
