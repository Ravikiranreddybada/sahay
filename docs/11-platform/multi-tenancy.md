# Multi-tenancy

## The idea

An organisation is configuration, not a copy of the app. The same LangGraph engine runs each turn. The
organisation decides which agents run, which documents are searched, which doctors can be booked, and what the
assistant is called.

```mermaid
flowchart TD
    Browser --> Token[Signed session token: user, role, organisation]
    Token --> API[FastAPI]
    API --> Settings[Organisation settings]
    Settings --> Graph[LangGraph engine]
    Graph --> Guard[Safety rules, always on]
    Graph --> Index[Search index of this organisation]
    Graph --> Hub[MCP tool hub]
    Hub -->|agent on?| Tools[Domain tools]
    Tools --> DB[(PostgreSQL)]
    Graph --> Trace[Traces] --> Console[Console and analytics]
```

## Where the organisation comes from

1. The visitor picks an organisation. The web app asks for a session: `POST /v1/auth/dev-login {persona, org}`.
2. The API signs a token that holds the organisation id.
3. Every later request reads the organisation from that token. No tenant route accepts an organisation id.

So a changed URL or request body cannot move a session to another organisation.

## What is separate

| Item | How it is kept apart |
|---|---|
| Patients | Each visitor gets a private copy per organisation: `U1001-<visitor>-<org>` |
| Appointments | `org_slots`, keyed by organisation and visitor copy |
| Refill requests | `refill_requests`, keyed by the patient copy |
| Settings | `org_settings`, keyed by visitor and organisation |
| Documents | One in-memory search index per organisation |
| Answer cache | The organisation is part of the cache tenant |
| Tools | The hub refuses a tool whose agent is off, even if the model asks for it |
| Analytics | Reads only the traces of this visitor's patients in this organisation |

Tests: `backend/tests/test_tenancy.py` checks that one organisation cannot read another one's documents,
bookings, settings, queue or analytics.

## What an administrator can change

- Accent colour, from eight checked colours.
- Greeting, up to a fixed length, on one line. It is shown to people. It is not sent to the model.
- Which optional agents run.

They cannot edit the model's instructions, and they cannot switch off the safety, knowledge or hand-off agents.
A free-text prompt box would let a tenant remove the safety rules, so there is none.

## Known limits

- The catalogue is code (`sahay/tenancy/catalog.py`). Adding an organisation needs a deploy.
- On the demo, isolation is by application checks. A database for real clients also gets PostgreSQL row-level security on every client table
  (`backend/sahay/store/lock.py`, `tests/test_live_lock.py`); the API refuses to start without it.
- The console opens without a login, because every visitor only sees a private copy. A real product needs
  staff accounts for each organisation.
