# Migration numbering

Migration files use a numeric prefix and are applied in ascending numeric order.
Existing gaps are intentionally retained; published migration numbers are never
renumbered or reused.

## Allocations

| Number | Content |
|---|---|
| `001`-`003` | outbox, observability and handoffs, domain store |
| `004`-`009` | no allocation; the gap is intentionally retained |
| `010`-`012` | inbound jobs, indexes, typed dates |
| `013` | append-only access audit |
| `014` | consent grants, receipts and member contacts |
| `024` | feedback reviews (eval cases from thumbs-down turns) |
| `015`, `016` | trace indexes, pgvector |
| `017` | outbox dedupe key, dead-letter and keyset indexes |
| `018` | disclaimer acceptance |
| `019` | WhatsApp ownership and confirmation codes |
| `020` | erasure bookkeeping |
| `021` | demo email accounts (public demo sign-up) |
| `022` | durable session revocations when Redis is unavailable |
| `023` | per-visitor demo copies, daily model-call counts, per-account record-number keys |
| `024` | reviews of thumbs-down answers |
| `025` | outside MCP clients: registrations, consent requests, codes and tokens |
| `026` | medicine reminders and taken or skipped doses |
| `027` | visit-brief share links (hashed token, no health data) |
| `028` | notes a person asked to be remembered across chats |
| `029` | organisations: slot ownership, per-visitor settings, medicine refill requests |
| `030` | live clients: organisations, people, invitations, patients, settings, connections, usage, documents |
| `031` | search chunks of a client's own documents (needs pgvector) |
| `034` | organisation reports (numbers only) and schedules |
| `035` | events of a client (ids only), webhooks, staff alerts and the website chat |
| `033` | staff sign-ins to Slack, Gmail and Calendar, and actions that wait for a yes (sealed) |
| `032` | links to a report (hashed token, no health data) |

`013` and `014` were reserved before `015` and `016` shipped. The runner applies every file
that has not been applied yet, so a database already at `016` picks them up.

New migrations use a number above the highest existing number, then update this table.
Apply migrations (`python -m sahay.channels.migrate_outbox`) **before** rolling out code that
needs them: without `013` every family-record read fails closed, and without `019` WhatsApp
messages cannot be processed.

A file containing `CONCURRENTLY` runs outside a transaction, one statement at a time. Keep such
files to plain statements: whole-line comments only, and no semicolon inside a string or function
body. A concurrent index build that fails leaves an invalid index that `IF NOT EXISTS` will skip;
drop it before rerunning.

A **live** database also needs the lock: `SAHAY_PLATFORM_LIVE=true python -m sahay.store.lock` after each
migration. It turns on row-level security by organisation. Never run it on the demo database.
