# Security and Compliance

| Area | Control |
|---|---|
| AuthN | OIDC/JWT from the platform's identity service; API never trusts a `user_id` in the body in prod (dev accepts it for the demo) |
| AuthZ (data) | MCP hub injects the authenticated `user_id`; every tool filters by it (row-level ownership) |
| AuthZ (actions) | Per-intent tool allow-list; write tools need explicit confirmation; read-only mode on injection suspicion |
| PII | Redaction at ingress (Aadhaar-Verhoeff, PAN, card-Luhn, phone, email, UPI); raw text never stored |
| PHI to LLM provider | Minimum necessary: redacted query + only this user's tool fields needed; zero-retention agreements; Bedrock in-region option |
| Secrets | AWS Secrets Manager; rotated; never in env files in prod |
| Transport | TLS 1.2+ at ALB; mTLS/SG-restricted internal ALB for MCP servers |
| Network | Private subnets for all services; egress only via NAT to provider endpoints (allow-list) |
| Abuse | WAF rate rules, per-user token bucket, per-address limit on routes that need no sign-in (`X-Forwarded-For` believed only from `SAHAY_TRUSTED_PROXY_CIDRS`; the API image runs uvicorn with `--no-proxy-headers`), request size limits (message ≤ 2,000 chars) |
| Prompt injection | Direct: scoring + capability reduction; indirect: data tags + scrub |
| WhatsApp ownership | A number acts for an account only after it sends back a one-time code from the app. A write is confirmed only by a fresh, single-use code bound to that exact pending action. The `simulate` route exists only in dev and the public demo, where a visitor can use only their own numbers |
| Family consent | Granted with a code sent to the member's ops-registered phone (never the holder's own); every grant and revocation writes a receipt; the member can withdraw without an account. No real OTP provider is built: dev uses a local fake, elsewhere the grant flow is unavailable |
| Medicine safety | Interaction coverage is `known_interaction`, `known_none` or `unknown`; an unlisted pair is unknown and the answer says so |
| Sessions | Local tokens carry a `jti`; logout and account deletion revoke them (Redis, else the database, failing closed) |
| Public demo | `SAHAY_ENV=demo`: a private copy of the demo data per visitor, read-only operations view unless `SAHAY_OPS_KEY` is entered, daily model-call cap, account deletion ([deployment-free.md](deployment-free.md)) |
| Audit | Every write tool call traced. Family-record reads (allowed and denied) and consent changes go to the append-only `access_audit` table (identifiers, scope, outcome; no record values); an allowed read fails if it cannot be recorded. Retention 365 days by default |
| Erasure and export | One registry (`store/erasure.py`) covers every member-keyed store; each reports `erased`, `retained` (with reason) or `failed`; failures are queued and retried. Erasure needs a recent sign-in. Backups are outside this (see `10-production-plan/erasure-backup-gap.md`) |
| DPDP Act 2023 | Purpose limitation; disclaimer acceptance (`disclaimer_gate`, draft wording) and the retention job (`retention`, engineering defaults, not legal advice) are **off** by default and on in the public demo; breach runbook |
| Supply chain | Pinned deps, `pip-audit` + Dependabot in CI, image scanning (ECR) |

## Photos and documents sent to a model
Reading an upload sends the picture (or the PDF's text) to the configured model provider as it is: names and other
personal details in it are **not** redacted first, unlike chat text. The screen says so before the upload and asks for
made-up documents only. The picture is not stored; the draft text and rows are encrypted per account. Before real
patient documents: a provider contract that rules out training and retention, and explicit consent.
A turn's trace keeps the redacted question and, so a thumbs-down can be reviewed, the first 800 redacted characters of the answer.
Both are erased with the account.

## Voice
With `SAHAY_STT_ENDPOINT` set, recordings go to that service and are not stored by Sahay. Without it, the browser's speech
recognition runs, which in some browsers sends audio to the browser vendor.

## Saved notes
Only what the person types; included in export and erasure. Never an input to emergency triage or to fact checking.

## Shared visit brief
Anyone holding the link can read the brief until it expires or is removed. The token is 256-bit, stored hashed, carried after `#`
so it stays out of access logs, and no health data is copied for the link. It stops working when the sharer's consent to a
relative's records ends. The reader is not identified; the audit records that the link was opened, not by whom.

## Medicine reminders
Stored per account with the dose log; included in data export and erasure. A relative's reminders are hidden when their consent ends.

## Installed app
The service worker caches one static page, the offline emergency numbers. No record or conversation is stored by it.

## Outside apps (MCP gateway)
- Read tools only. The account comes from the token; no tool takes a user id. The internal MCP servers stay unexposed.
- A signed-in member approves each app and can remove it in Health → Connected apps. Account erasure removes it too.
- Codes and tokens are stored hashed. Calls are rate limited per account and written to the access audit.
- Registration is open, as the protocol expects, so **an app's name is whatever it claims**; the approval screen says so.
- What an app reads leaves Sahay's control: the outside assistant's own privacy terms apply to it.
