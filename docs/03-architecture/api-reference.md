# API Reference (FastAPI)

Base: `http://localhost:8000` · OpenAPI at `/docs`.

Auth: `Authorization: Bearer <token>`. **member** tokens carry the user id (the body never does); **ops** tokens (or `X-Ops-Key`) open the operations routes; **viewer** tokens (public demo) may read them, limited to the visitor's own traces, handoffs, messages and reminders, and cannot change anything. Rows marked "ops" below with a GET also accept a viewer, except `/v1/channels/outbox/dead`. Dev mints tokens with `/v1/auth/dev-login`, or for email accounts made through `/v1/auth/dev-signup` and `/v1/auth/dev-signin` (demo only, same gate). Google sign-in goes through Neon Auth into the same accounts (`/v1/auth/neon`): enable Auth with the Google provider on the Neon branch, add the web origin to its trusted domains, set `SAHAY_NEON_AUTH_URL` (API) and, on the web, `NEON_AUTH_BASE_URL`, `NEON_AUTH_COOKIE_SECRET` (32+ characters) and `NEXT_PUBLIC_NEON_AUTH=true` (build time). Neon's shared Google credentials are for development only. Closing a Sahay account does not yet delete the user row Neon Auth keeps in `neon_auth`.

| Method | Path | Auth | Body / Query | Returns |
|---|---|---|---|---|
| POST | `/v1/auth/dev-login` | — (dev and demo) | `{persona: U1001\|U1002\|U1003\|ops, visitor?}`; `X-Ops-Key` for full ops | `{token, role, sub, visitor?}`. In demo mode a family is a private copy and `ops` without the key is role `viewer`; a wrong key is 403 |
| POST | `/v1/auth/logout` | any session | — | Revokes this session |
| DELETE | `/v1/me/account` | email account, **recent sign-in** | — | Erases every store, then the login; the account is kept if erasure is incomplete |
| POST | `/v1/me/sample-records` | email demo account | — | Copies the first demo family into an empty account; 409 if it already has records |
| POST | `/v1/me/family` | email demo account | `{name, relation: father\|mother\|child, born}` | A child gets upcoming sample doses; a parent starts without consent. Up to 6 |
| GET | `/v1/channels/whatsapp/numbers` | ops or viewer | — | Numbers the simulator may send from |
| POST | `/v1/auth/dev-signup` | — (dev only) | `{name, email, password (8+), city?}` | `{token, role, sub, name, city, email}`; 409 if the email exists |
| POST | `/v1/auth/dev-signin` | — (dev only) | `{email, password}` | same as sign-up; 401 on a wrong email or password |
| POST | `/v1/auth/neon` | — (dev only) | `{token}` from Neon Auth (Google sign-in) | same as sign-up; 404 without `SAHAY_NEON_AUTH_URL`; 401 on a bad token or unverified email; 409 if the email has a password account |
| GET | `/v1/me` | member | — | Member name, city, plan |
| POST | `/v1/chat` | member | `{thread_id?, message}` | `TurnResponse` (JSON) |
| POST | `/v1/chat/stream` | member | same | SSE: `node` events, then `final` |
| POST | `/v1/chat/confirm` | member | `{thread_id, approved}` | `TurnResponse` (resumes the paused graph); 409 if nothing pending |
| POST | `/v1/chat/confirm/stream` | member | same | SSE, as above |
| GET | `/v1/threads/{thread_id}` | member | — | Own conversation only |
| POST | `/v1/feedback` | member | `{trace_id, rating, comment?}` | ok (own traces only) |
| GET | `/v1/feedback/review` | ops or demo viewer (own only) | | Thumbs-down turns not yet decided |
| POST | `/v1/feedback/review/{trace_id}` | ops | `{decision, message, persona, intent, must_contain, must_not_contain}` | Approved or rejected; an approval returns the eval case |
| GET | `/v1/feedback/cases` | ops | | Approved cases, pulled into `evals/feedback_cases.yaml` |
| GET | `/v1/traces?limit=` | ops | — | Recent traces (summary rows) |
| GET | `/v1/traces/{trace_id}` | ops, or member for own turn | — | Full span tree |
| GET | `/v1/traces/{trace_id}/otlp` | ops, or member for own turn | — | The trace as OTLP/JSON (GenAI conventions, privacy allow-list) |
| GET | `/v1/traces/{trace_id}/cost` | ops, or member for own turn | — | Estimated token-price cost and cache-hit mix |
| GET | `/v1/safety/rules` | ops | — | Threat rule pack: ids, OWASP category, weights, examples |
| GET | `/v1/health/members` | member | — | Self + family on the account, with consent status, scopes, expiry |
| GET | `/v1/health/overview?member=` | member | `member`: father / mother / first name | Medicines (molecules, duplicates, interactions), lab trends, visit brief — same MCP tools and consent checks as chat |
| POST | `/v1/health/documents/draft` | member | PDF or JPEG/PNG/WebP multipart file (up to 4 MB through the web proxy) | Encrypted draft with `rows` read by the model (null with the offline engine, which cannot read photos); no health record write |
| POST | `/v1/health/documents/confirm` | member | `{document_id, medicines?, results?}` | Confirms the draft; rows given are saved to the member's own record and the medicine check is returned. Lab values with an unknown test or unit are not charted |
| GET | `/v1/me/data` | member | — | Right of access (DPDP Act 2023): the account's records, plus `stores` (every registered store), `complete` and `failed_stores` |
| DELETE | `/v1/me/history` | member, **recent sign-in** | — | Right to erasure for conversation data across every registered store: `{complete, retry_queued, stores[]}` with each store `erased`, `retained` (with the reason) or `failed` |
| GET | `/v1/me/disclaimer` | member | — | `{required, accepted, …}` and the current wording version |
| POST | `/v1/me/disclaimer` | member | `{version}` | Records acceptance; 409 if the wording changed |
| GET | `/v1/consents` | member | — | Family consents this account holds, and their receipts |
| POST | `/v1/consents/requests` | member | `{member_id, scopes[], duration_days}` | Sends a code to the family member's registered phone |
| POST | `/v1/consents/requests/{request_id}/verify` | member | `{code}` | Creates the consent and its receipt |
| POST | `/v1/consents/{consent_id}/revoke` | member | — | The account holder stops their own access |
| POST | `/v1/consent-revocations` | — (per-address limit) | `{receipt_id}` | Family member starts a withdrawal; a code goes to the registered phone. The answer does not reveal whether the receipt exists |
| POST | `/v1/consent-revocations/{request_id}/verify` | — (per-address limit) | `{code}` | Withdraws the consent |
| POST | `/v1/ops/members/{member_id}/contact` | ops | `{phone}` | Registers a family member's verified phone (never the account holder's own) |
| POST | `/v1/me/whatsapp/link-code` | member | — | `{code, send: "LINK <code>", expires_in_s}`; send it from the phone to link it |
| GET | `/v1/me/whatsapp` | member | — | Linked numbers, masked |
| DELETE | `/v1/me/whatsapp` | member | — | Unlinks every number |
| GET | `/v1/handoffs?limit=&before=` | ops | — | Handoff tickets, open first |
| POST | `/v1/handoffs/{ticket_id}/resolve` | ops | `{note?}` | Resolves an open ticket |
| POST | `/v1/handoffs/{ticket_id}/reply` | ops | `{message, close?}` | A reply the member sees; 404 unless the ticket is open |
| GET | `/v1/me/handoffs` | member | — | Own tickets: status and replies. Never the context packet or the resolve note |
| GET | `/v1/evals/latest?set=golden\|heldout` | ops | — | Latest eval report |
| GET | `/v1/kb` | ops | — | Indexed docs, versions, stale flags, scheduled versions |
| POST | `/v1/kb/reindex` | ops | — | Incremental re-index stats |
| GET/POST | `/v1/channels/whatsapp/webhook` | Meta signature (per-address limit) | Cloud API payload | Verify handshake / accept messages |
| POST | `/v1/channels/whatsapp/simulate` | ops or viewer (own numbers), **dev and demo only** (404 otherwise) | `{phone, text}` | Runs one inbound message synchronously |
| GET | `/v1/channels/outbox?limit=&before=` | ops | — | Outbound messages: `pending`, `retry`, `sent`, `simulated`, `dead` |
| GET | `/v1/channels/outbox/dead?limit=&before=` | ops | — | Messages that exhausted their delivery attempts |
| GET | `/v1/reminders/due` | ops | — | Reminders a sweep would send now |
| POST | `/v1/reminders/run` | ops | — | Runs the sweep (each dose reminder is queued once; delivery is at-least-once) |
| GET | `/v1/meta` | — | — | Engine mode, models, versions, tools, breakers, storage backends |
| GET | `/healthz`, `/readyz` | — | — | Liveness / readiness |
| GET | `/metrics` | — (bind internally) | — | Prometheus |

## `TurnResponse`
```json
{
  "thread_id": "t-…", "trace_id": "…",
  "status": "answered | needs_confirmation | escalated | busy | consent_required",
  "answer": "Order ORD-1042 … [tool:get_order_status]",
  "intent": "order_status", "confidence": 0.86,
  "citations": ["tool:get_order_status", "medicine_delivery#delivery-times"],
  "grounded": true, "abstained": false, "cache_hit": false,
  "stale_sources": [], "handoff_ticket": null, "degraded": false,
  "pending_action": null,
  "totals": {"latency_ms": 41.2, "tokens_in": 1830, "tokens_out": 96, "cost_usd": 0.0, "llm_calls": 3, "tool_calls": 1}
}
```
`consent_required` is returned only while the `disclaimer_gate` flag is on and the member has not accepted the current notice. Emergency messages are never gated.

Errors: `401` no/invalid session; `403` wrong role, or a sign-in older than `SAHAY_REAUTH_MAX_AGE_S` on an irreversible action (header `X-Reauth-Required: 1`; OIDC access tokens must carry `auth_time`); `429` with `Retry-After` when rate-limited; `422` on invalid body or cursor. A failure inside the graph is **not** an HTTP error: it returns `status: escalated`, `intent: system_error` and a handoff ticket (ADR-0015).

## Paging
List routes with `before=` return a plain array. When there is another page, the `X-Next-Cursor` response header holds the value to pass as `before`. `limit` is clamped to 1–200.

## Per-address limits
Routes that need no sign-in are limited per client address (`SAHAY_IP_RATE_LIMIT_PER_MIN`, webhook: `SAHAY_WEBHOOK_IP_RATE_LIMIT_PER_MIN`). `X-Forwarded-For` is believed only when the direct peer is inside `SAHAY_TRUSTED_PROXY_CIDRS`.

## Interaction coverage
Medicine tool results carry `interaction_coverage`. `coverage_note` and `unchecked_medicines` appear when part of the check is unknown. A pair the source does not list is **unknown**, never "no interaction".

## Outside MCP clients (read-only)
On when `SAHAY_MCP_PUBLIC_URL` is set; `SAHAY_WEB_PUBLIC_URL` is where the person approves.

| Path | Auth | Returns |
|---|---|---|
| `/.well-known/oauth-protected-resource/mcp-gateway`, `/.well-known/oauth-authorization-server` | none | discovery |
| `/register`, `/authorize`, `/token`, `/revoke` | OAuth 2.1, PKCE (S256), rate limited by address | dynamic registration and tokens (1 h access, 30 d refresh, rotated) |
| `/mcp-gateway` | bearer access token | MCP over Streamable HTTP: the read tools the token's scopes allow |
| `GET /v1/me/connections`, `DELETE /v1/me/connections/{id}` | member | apps connected to this account; remove one |
| `GET`, `POST /v1/me/connections/requests/{id}` | member | what is being asked; `{approve}` returns the redirect |

Scopes: `orders:read`, `care_services:read`, `claims:read`, `care_journeys:read`, `health_records:read`.

## Medicine reminders
In-app only. The person chooses the times; the medicine must be on the current list, read under the same consent as the chat.

| Path | Body | Returns |
|---|---|---|
| `GET /v1/me/med-reminders?member=` | | reminders with today's doses (`due`, `later`, `taken`, `skipped`) and `refill_due` (within 7 days); days are India time |
| `POST /v1/me/med-reminders` | `{member, medicine, times: ["08:00"], refill_on?, confirm: true}` | `{id}`; replaces an earlier one for that medicine |
| `POST /v1/me/med-reminders/{id}/doses` | `{time, status: "taken"\|"skipped"}` | |
| `DELETE /v1/me/med-reminders/{id}` | | |

## Shared visit brief
| Path | Auth | Notes |
|---|---|---|
| `GET /v1/me/briefs`, `DELETE /v1/me/briefs/{id}` | member | own links, remove one |
| `POST /v1/me/briefs` | member | `{member, days: 1-7, confirm: true}` returns `{id, token, expires_at}`; the token is shown once |
| `POST /v1/briefs/open` | none, rate limited by address | `{token}` returns the brief, read live under the sharer's current consent; every open is audited |

## Memory across chats
`GET /v1/me/memory`, `POST /v1/me/memory` `{text}` (3 to 200 characters, 10 notes), `DELETE /v1/me/memory/{id}`; member only.
A note that reads as an emergency or as an instruction to change the assistant's rules is refused; personal numbers are masked.

## Voice
`GET /v1/media/voice` says whether a speech service is configured (`SAHAY_STT_ENDPOINT`). With one, the chat records and
`POST /v1/media/transcriptions` (`file`, `language` as two letters, rate limited, about 4 MB) returns `{text, language}`; the
person reads it and presses send. Without one, the browser's own recognition is used. Replies are read aloud by the device's
voices; `/v1/media/synthesize` has no screen. A service to run: `backend/scripts/stt_server.py` (faster-whisper).

Checked on 2026-12-11 with Whisper `small` on CPU and synthetic speech: the English question came back word for word; in the
Hindi one the word "order" was wrong. No real speaker or Indian accent was tested.

## FHIR R4
`GET /v1/me/fhir` (member, rate limited): a `collection` bundle of the member's medicines (`MedicationStatement`), lab results
(`Observation`) and their children's given vaccines (`Immunization`). Names are text; no terminology codes.
`POST /v1/health/documents/draft` also takes a bundle (`application/json` or `application/fhir+json`): current medicines and
numeric results are parsed (no model) into the same rows a person reviews before saving. Other resources are ignored.
