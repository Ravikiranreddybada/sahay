# Free demo deployment: Vercel, Render, Neon

For a public demo with synthetic data only. It is not production: demo login is open to anyone
with the link. Never enter real health information. For production see [deployment-aws.md](deployment-aws.md).

## What `SAHAY_ENV=demo` does (2026-12-11)
- **Private copies.** A visitor who picks a demo family gets their own copy of it (`U1001-<id>`), dated today,
  swept after `SAHAY_DEMO_SANDBOX_TTL_S` (13 h) or beyond `SAHAY_DEMO_SANDBOX_MAX` (500). The browser keeps a signed
  visitor token. One visitor's cancellations and bookings are not seen by another.
- **Operations is read-only** (role `viewer`): own traces, handoffs and outbox only, plus the knowledge base,
  evals and safety rules. Entering `SAHAY_OPS_KEY` (at least 24 characters) in the Operations banner gives
  full access. Without the setting nobody has it.
- No API docs or OpenAPI, no fake OTP sender. Retention and the disclaimer gate are on (feature flags).
- Model calls are capped per day (`SAHAY_LLM_DAILY_CALL_LIMIT`, `..._PER_USER`); past the cap the offline
  engine answers and the turn is marked degraded. This caps calls, not money: set a limit in the model
  provider's console as well.
- The API refuses to start with the default or a short (<32 characters) auth secret.
- `demo` also starts without a database, on SQLite, and logs a warning. On a free instance that disk is
  temporary: accounts, records and logouts are lost on every restart. A signed-out token that has not yet
  expired works again after a restart.
- Email accounts can be deleted from the Health tab. Email verification, password reset and a bot check on
  sign-up are not built (they need provider keys).

| Part | Host | Config |
|---|---|---|
| Web (`web/`) | Vercel, project `sahay-web` | environment variables below |
| API (`backend/`) | Render, free web service | [`render.yaml`](../../render.yaml) |
| Database | Neon Postgres (**set up on the live service 2026-12-15**) | one connection string |

**The live service uses Neon (set 2026-12-15).** `SAHAY_DATABASE_URL` is the direct (non-pooler) connection string of
the Neon project. Before this, on 2026-12-11, it had no database and ran on SQLite.
The service was not created from the blueprint, so it still runs the image's default command with **no migrate or
seed step**. The schema (22 migrations) and demo seed were applied by hand with
`python -m sahay.channels.migrate_outbox` and `python -m sahay.store.seed_demo` (needs `SAHAY_DEV_LOGIN=true`).
A new or reset Neon branch needs that again, or set the service's Docker command to the one in `render.yaml`.

No GPU or model server is needed. Without an LLM key the offline engine answers.
Redis: the live service uses Upstash Redis (set 2026-12-15) for rate limits and the daily model-call budget. It needs
`SAHAY_REDIS_URL` (`rediss://default:<token>@<host>:6379`) and, from Render, longer timeouts: with the 0.25 s default
`/readyz` returned 503, so `SAHAY_REDIS_SOCKET_TIMEOUT_S=2.0` and `SAHAY_REDIS_SOCKET_CONNECT_TIMEOUT_S=3.0` are set.
Without a Redis URL, run a single API instance.

## Steps
1. Push the code to the GitHub branch the hosts deploy from. The repository is public.
2. **Neon:** create a project. Copy the **direct** connection string (host without `-pooler`),
   keeping `?sslmode=require`. The app uses session advisory locks, which a pooled connection breaks.
3. **Render:** New > Blueprint, pick the repository. Enter `SAHAY_DATABASE_URL` and `SAHAY_OPS_KEY`
   (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`); optionally
   `GEMINI_API_KEY` or `ANTHROPIC_API_KEY`. At start the service applies migrations, seeds the
   demo personas into an empty database, then serves. Check `https://<service>.onrender.com/readyz`.
4. **Vercel:** in `sahay-web`, set Root Directory to `web`, and set
   `BACKEND_URL=https://<service>.onrender.com` and `NEXT_PUBLIC_DEMO_AUTH=true`. Redeploy.
   `NEXT_PUBLIC_DEMO_AUTH` is read at build time: a build made before it was set stays in
   secure sign-in mode and shows "Checking your secure session…". In demo mode "Sign up" opens `/signup` and
   "Log in" opens `/login`: visitors make an email account (stored, hashed, in Neon through migration 021) or
   pick a demo family; `/auth/login` redirects to `/login`.

## Limits
- Free instances sleep when idle, so the first request can be slow. The web app pings `/api/readyz` on load and says it is
  waking the server if the answer takes more than 3 seconds. Check current plan limits.
- The API is kept awake from 09:00 to 21:00 IST: a daily Vercel cron (`web/vercel.json`, 09:00 to 10:00 IST) and
  `.github/workflows/keep-awake.yml` wake it, then it pings itself (`backend/sahay/api/idle.py`). GitHub runs only a few
  of that workflow's scheduled times each day, so the cron is there as well. This uses about 380 of the 750 free Render hours, which all free services in the
  workspace share. Outside those hours the first visit takes about 30 seconds. Change the hours with
  `SAHAY_KEEP_AWAKE_FROM_HOUR` and `SAHAY_KEEP_AWAKE_TO_HOUR`; equal values turn it off.
- Neon gives 100 compute hours a month and stops the database when they are used. An idle API runs its clean-up once an
  hour, not each minute, so the database can sleep.
- The shared seed rows keep the dates of the day the database was seeded; each visitor's copy is dated the day
  it is made. Email accounts are not copies.
- All browser traffic reaches the API through the web proxy, so unauthenticated rate limits are shared.
- Gemini's free tier allows 500 requests a day for each model (seen on 2026-12-26). When the main model has none left,
  the router asks the backup model (`fallback` in `sahay/llm/models.yaml`), and only then uses the offline engine.
- A free LLM tier may use prompts to improve the provider's models. Check its terms.

## What was checked (2026-12-05, locally)
The API image was built and run with a 512 MB limit against an empty `pgvector/pgvector:pg16`
database: migrations and seed ran, `/readyz` returned ok, and vaccination, appointment, order,
lab search and emergency messages answered without errors (about 111 MB used, offline engine).
Nothing was run on Vercel, Render or Neon. Write confirmation was not exercised.

## What was checked (2026-12-08)
Locally, on the then-uncommitted `work/build-first-plan` tree (now on `main` as e247433): API on SQLite (offline engine) and the web
production build with `NEXT_PUBLIC_DEMO_AUTH=true`. A Playwright crawl at desktop and phone sizes opened
every screen and clicked every button: landing links, quiz and menus; all chat demo questions for each
persona, including both write confirmations, emergencies in English and Hinglish, injection and
cross-user probes; Health download, PDF upload and erase; the WhatsApp simulator and reminder sweep;
Traces, Evals, Re-index and Resolve. Fixes from this pass are INC-020 to INC-026 in the incident log.
Backend tests: 349 passed, 9 skipped. Eval gate passed.

## Live deploy (2026-12-08)
That tree was committed as e247433 and fast-forwarded onto `main`, which is now the only branch; the old
branches are kept as `archive/*` tags. Both hosts deploy `main` on push:
- **Render** `sahay-api` (`https://sahay-api-ki2z.onrender.com`, auto-deploy from `main`): deploy of e247433 live.
- **Vercel** `sahay-web` (`https://sahay-web-nu.vercel.app`): `NEXT_PUBLIC_DEMO_AUTH=true` added for Production
  and Preview with the CLI, then production redeployed (`vercel redeploy --target production`).

Checked against the live site after the deploy: `/auth/login` redirects to `/app` (no 503), `/readyz` ok;
as U1001 the vaccination answer is grounded, booking asks for confirmation, order status answers, and chest-pain
messages in English and Hinglish escalate. Not checked: confirming a write, and the browser UI clicks.
The API runs in Gemini mode and turns took 26–45 s; the first booking attempt hit the 45 s turn budget and
answered `system_busy`, and the retry worked.

Redeploy by CLI: push to `main` (both hosts follow it), or `render deploys create <service-id>` and
`npx vercel redeploy <production-url> --target production` from `web/` (run `vercel link` first).

## After each deploy
`cd backend && ../.venv/bin/python -m evals.smoke https://<api-host>` presses every suggested button of the four organisations as a demo visitor.
It never confirms a write. An error, a refusal or an answer from the fallback engine fails the check. It takes a few minutes, because it stays inside
the free model limit.

## UI audit (2026-12-08, later)
Locally, not on the live hosts: the app was rethemed to the landing palette, the details rail overlap was
fixed, and `/login` and `/signup` were added with demo email accounts (INC-027 to INC-031). Checked with
`web/e2e/audit.spec.ts` plus the existing specs against a production build with `NEXT_PUBLIC_DEMO_AUTH=true`
and the offline engine: 22 of 22 passed, covering every landing link and button, sign up, log in, wrong
password, taken email, sign out, demo family and operations pickers, every app tab, starters, menu, rating,
new chat, write confirmation, the rail at 1280/1440/1920px, the drawers at 1024 and 390px, dark OS mode, and
axe (WCAG 2.1 AA, no serious or critical findings) on `/`, `/login`, `/signup` and `/app`. Backend: 351
passed, 9 skipped. Account storage on Neon was not exercised locally; it uses migration 021 on deploy.

## Live deploy of 0377f85 (2026-12-08)
Pushed to `main`; Vercel and Render deployed it. Against `https://sahay-web-nu.vercel.app`, 9 audit tests
passed: every landing link and button, sign up (account stored on Neon through migration 021), wrong
password, taken email, sign out and log back in, demo family and operations pickers, the rail never
overlapping the chat at 1280/1440/1920px, and the app staying light in dark OS mode. Chat answers, tabs and
axe were checked locally only; on the live API they depend on Gemini latency.

## Browser checks against a running demo-mode stack
`web/e2e/demo-mode.spec.ts` covers the rules above. It needs a stack in `demo` mode:
```bash
cd web && BASE_URL=https://sahay-web-nu.vercel.app OPS_KEY=... \
  npx playwright test -c playwright.target.config.ts demo-mode
```
It creates throwaway accounts and visitor copies in that stack's database.

## What was checked (2026-12-11, locally)
`demo` mode on a local Postgres 16 that had first been migrated and seeded with the code deployed before
this change, then upgraded (migrations 022 and 023 applied), offline engine, web production build:
the 7 tests in `demo-mode.spec.ts` passed, including the WhatsApp confirmation code and a 2 MB PDF upload.
The earlier audit and specs (22 tests) passed in `dev` mode. Backend: 406 passed, 9 skipped; eval gate passed.

## Live deploy and check (2026-12-11)
`main` at 5ffd706 deployed to Render and Vercel, with `SAHAY_ENV=demo`, `SAHAY_OPS_KEY` and the limits from
`render.yaml` set on the service. Against the live site:
- `demo-mode.spec.ts`: 7 of 7 passed (Gemini mode).
- `/docs` and `/openapi.json` return 404; `ops` without the key is `viewer`, with the key `ops`.
- Three emergencies the keyword rules miss were escalated by the model check, in about 1.5 s each; an old-surgery
  insurance request, an order and a vaccine question were answered normally (3 to 6 s). Six messages, not a benchmark.
- Not checked: restart behaviour, the daily call cap, the maintenance sweep.
- CI: every step passes except `pip-audit`, which reports four `orjson` advisories with no fixed release
  (PYSEC-2026-4403 to 4406). The gate is left failing.

Later the same day, `main` at d395b8f: `demo-mode.spec.ts` 10 of 10 passed on the live site (adds the waking-server
notice, WhatsApp number linking and family access).

`main` at 8b60e46: `demo-mode.spec.ts` 12 of 12 on the live site, and `photo-records.spec.ts` passed with Gemini reading
one synthetic prescription photo (not an accuracy measure). In an earlier live run the family access test timed out once
waiting for "Access closed"; it passed alone and in the next full run. Cause not found.
