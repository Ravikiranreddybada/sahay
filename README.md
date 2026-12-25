# Sahay

**A healthcare assistant where the database decides what is unsafe, the model only explains it, and nothing changes without a yes.**

Families in India handle medicines, reports and claims from many doctors. A chatbot that guesses is dangerous there. Sahay reads the record first, shows its source, and stops for a confirmation before it changes anything. The same engine runs a separate assistant for a hospital, a clinic, a laboratory and an insurer.

[![CI](https://github.com/Ravikiranreddybada/sahay/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Ravikiranreddybada/sahay/actions/workflows/ci.yml)

**[Open the demo](https://sahay-web-nu.vercel.app/demo)** (no login) · **[Family app](https://sahay-web-nu.vercel.app/app)** · [Measured results](https://sahay-web-nu.vercel.app/metrics) · [Documents](docs/README.md)

> [!NOTE]
> This is a portfolio project. The organisations and patients are invented, no clinician reviewed it, and nobody answers a care request. Do not enter real health data.

## Results

| What | Result | How it was measured |
|:---|:---|:---|
| Normal words for booking, cancelling and moving | **58 of 59** | Real Gemini, one run, 2026-12-25 |
| Emergencies found | **22 of 22** | Same run |
| Ordinary questions not treated as an emergency | **11 of 12** | Same run |
| Advice, records and prices in normal words | not complete | 57 phrases. The free daily limit ended the run |
| Fixed test set and held-out set | 62 of 78, 21 of 24 | Real Gemini, 2026-12-17, before the latest fixes |
| Right document in the first five | 58 % → **93 %** | 81 questions; hashed words → Gemini embeddings (not switched on in the demo yet) |

The author's coding agent wrote the phrases and used them to improve the app, so this is a development set, not an independent test. The two failures were fixed after the run, and that fix is not yet measured on Gemini. [Method and all numbers](docs/06-evals/eval-strategy.md)

## Try it in two minutes

1. In the [demo](https://sahay-web-nu.vercel.app/demo), at Sunrise Hospital, write **“Find a cardiologist”**, then **“the 10:00 one”**. A card asks before it books.
2. Write **“move it to the next day”**. Again, a card asks first.
3. Change to Harborline Health Cover and ask **“Show my claims”**. The hospital booking is not there.
4. In the [family app](https://sahay-web-nu.vercel.app/app), ask if a parent can take one more medicine. The answer comes from the interaction table, with its source.

## How a question travels

```mermaid
flowchart TD
    Person([Person]) --> Web[Next.js web app]
    Web -->|HTTPS + event stream| API[FastAPI]
    API -->|signed session identity| Guard[Safety and privacy guard]
    Guard -->|a fixed rule or the model check finds an emergency| Emergency[Fixed emergency guidance]
    Guard -->|ordinary request| Graph[LangGraph agent]
    Graph -->|member-scoped reads| Tools[MCP domain tools]
    Graph -->|current policy| RAG[Hybrid retrieval]
    Tools --> Evidence[Record + policy evidence]
    RAG --> Evidence
    Evidence --> Answer[Draft answer]
    Answer --> Verify[Grounding verifier]
    Verify -->|grounded response| Response[Stream response to person]
    Emergency --> Response
    Graph -->|proposed write| Confirm{Person confirms?}
    Confirm -->|yes, once| Tools
    Confirm -->|no| Response
```

It is **one assistant with ten permission scopes**, not ten agents. A scope owns its tools. If an organisation switches a scope off, the tool hub refuses its tools, even when the model asks for them.

## Three hard problems

**1. A model must not decide that two medicines are safe.** Brand names are resolved to molecules, and the pair is looked up in a table. A pair that is not in the table is *unknown*, never "safe", and the reply says to ask a pharmacist. A verifier rejects a draft that says something else. [Safety design](docs/03-architecture/safety-and-guardrails.md)

**2. Normal words, but one exact booking.** "The 10:00 one", "kal subah wala" and "move it to the next day" must each mean one slot. The app keeps what it showed as an offer. A person or the model can choose only from that offer. The card names the doctor, time and fee, and an idempotency key makes a second yes harmless. The first version understood only `Book slot S-201`, and every test was green, because the tests used the same words as the rules. [INC-033](docs/07-debugging/incident-log.md)

**3. A failed safety check must not look like "all clear".** Fixed emergency rules run first and never wait for a model. A model check can add an emergency, never remove one. If that check times out, the reply still shows 112 and 14416. A test fails the build when a broad `except` hides an error. [INC-034](docs/07-debugging/incident-log.md)

## Limits

- **No outside proof yet.** The author and a coding agent wrote all test cases. No real user, clinician or pharmacist checked it.
- **The interaction table is small** and made for the demo. Real use needs a licensed source.
- **Scale is a target, not a result.** 100,000 daily users is a [capacity plan](docs/04-system-design/capacity-estimation.md). The load test served 129 turns a second when 150 were offered, with no model. The demo's free model tier allows 15 calls a minute and 500 a day. After that, a simpler offline engine answers.
- **The demo separates organisations in the application only.** For real clients there is PostgreSQL [row-level security](backend/sahay/store/lock.py) on every client table, with [tests](backend/tests/test_live_lock.py), and the API does not start without it. It has served no real client.
- **Not running:** real WhatsApp (the demo has a simulator) and AWS (the Terraform is a design and was never applied).
- A coding agent helped to write this code. The [incident log](docs/07-debugging/incident-log.md) and the [decisions](docs/05-decisions/README.md) say what went wrong and why.

## What runs where

```mermaid
flowchart LR
    subgraph Demo[Public demo]
        Browser[Browser] --> Vercel[Next.js on Vercel]
        Vercel --> Render[FastAPI on Render]
        Render --> Agent[LangGraph]
        Agent --> Hub[MCP hub · five domain servers]
        Hub --> Neon[(Neon PostgreSQL)]
        Agent --> Policy[Versioned policies + hybrid retrieval]
        Agent --> Gemini[Hosted Gemini / offline fallback]
        Render --> Upstash[(Upstash Redis)]
    end
    Simulator[WhatsApp simulator] --> Render
```

## Run it locally

Use **Python 3.12** and **Node.js 22**. The offline sample flow needs no provider keys, PostgreSQL, Redis or Neon Auth.

**Terminal 1 — API** (start at the repository root):

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r backend/requirements.lock
.venv/bin/pip install --no-deps -e backend
cd backend
SAHAY_ENV=dev SAHAY_DEV_LOGIN=true SAHAY_LLM_PROVIDER=offline SAHAY_DATABASE_URL= SAHAY_REDIS_URL= ../.venv/bin/uvicorn sahay.main:app --port 8000
```

**Terminal 2 — web** (start at the repository root):

```bash
cd web
npm ci
NEXT_PUBLIC_DEMO_AUTH=true BACKEND_URL=http://127.0.0.1:8000 npm run dev
```

Open [localhost:3000/app](http://localhost:3000/app). Check API readiness at [localhost:8000/readyz](http://localhost:8000/readyz). `SAHAY_DEV_LOGIN=true` is for local development. The [local runbook](docs/08-build-plan/runbook-local-dev.md) covers tests, Compose and optional hosted services.

### See the hospital side

`./scripts/showcase.sh` starts a made-up hospital on your computer: hospital records, Slack, Gmail, Calendar, e-mail, webhooks and the website chat.
The Sahay code is real; the outside services and all data are stand-ins. Read [the showcase guide](docs/11-platform/showcase.md).

## Find your way around

| Path | Purpose |
|:---|:---|
| [`backend/sahay/`](backend/sahay/) | FastAPI, agent graph, MCP servers, retrieval, safety, health records, channels and storage |
| [`backend/evals/`](backend/evals/) · [`backend/tests/`](backend/tests/) | Eval cases and test suite |
| [`web/`](web/) | Next.js app, health views, simulator and operations UI |
| [`infra/terraform/`](infra/terraform/) · [`.github/workflows/`](.github/workflows/) | Proposed infrastructure and automation |
| [`docs/`](docs/README.md) | Start with the ten documents at the top of this index |
| [`mcp-java/`](mcp-java/) | The reminder tool again in Java 21 and Spring Boot, to show that a tool server can use another language. The demo does not run it |

[Contribution guide](CONTRIBUTING.md) · [Rules for coding agents](AGENTS.md) · [Security](SECURITY.md)
