# CLAUDE.md — Sahay

Work plan: **`docs/10-production-plan/`** (start at `README.md`). **Build-only since 2026-11-29** (ADR-0023).
Rules for agents are in `AGENTS.md` and `docs/10-production-plan/agent-protocol.md`. They apply to Claude too.

Short version:
- Build the `TODO` items in the phase files (A Core, B Models, C Platform, D Features), batch by batch.
- No test-writing, test runs, eval gates, `verify.sh`, human decisions or sign-offs are needed to finish an item or move on.
- **Phases E and F are different (owner rule, 2026-12-11):** an item is `BUILT` only when it is wired in, has a passing
  test and, if a user can see it, has been used in a real browser.
- An item is `BUILT` when the code is written, wired in, and the app still imports (web: `npm run build`).
- Never report something as tested, verified, measured or approved when it was not.
- Keep product safety behaviour intact: deterministic emergency triage, write confirmation, scoped consent.
- Git and deploys (owner rule, 2026-12-08): commit, push, merge to `main`, delete stale branches (archive each as a
  tag first) and deploy the free demo (Vercel web, Render API) without asking. Stage by path; never commit secrets.
- **Live demo hosting (owner rule, 2026-12-15): keep the live URLs current.** Web is on Vercel (`sahay-web`,
  https://sahay-web-nu.vercel.app), API on Render (`sahay-api`, `srv-dbbhfmuq1p3s73ckutdg`,
  https://sahay-api-ki2z.onrender.com), database on Neon PostgreSQL (project `dry-art-85203173`, org
  `org-square-truth-45666606`). After every change that affects the demo, commit and push to `main`, make sure the
  deploy went live (`render deploys list <id>`, `vercel ls`; Render auto-deploys on commit, Vercel needs the web
  project linked), and check the live URL. Do not leave the demo behind `main`.
  - Schema change (new migration): the Render service has **no migrate step**. Run
    `cd backend && SAHAY_ENV=demo ../.venv/bin/python -m sahay.channels.migrate_outbox` against Neon (URL in
    `backend/.env` as `SAHAY_DATABASE_URL`) in the same turn, then check the live API.
  - Vercel is not git-triggered. Deploy with `vercel deploy --prod --yes` from the **repo root** (the project's Root
    Directory is `web`, so running it inside `web/` fails). The root needs `.vercel/project.json` (copy `web/.vercel/project.json`;
    both are gitignored) and `.vercelignore` keeps the upload under 10 MB. The CLI is in `$(npm prefix -g)/bin` (not on PATH).
  - Render deploy: `render deploys create srv-dbbhfmuq1p3s73ckutdg --wait --confirm`.
  - Seed data change: `SAHAY_DEV_LOGIN=true ../.venv/bin/python -m sahay.store.seed_demo` (needs that flag).
  - Google sign-in runs through Neon Auth: `SAHAY_NEON_AUTH_URL` (Render); `NEON_AUTH_BASE_URL`,
    `NEON_AUTH_COOKIE_SECRET`, `NEXT_PUBLIC_NEON_AUTH=true` (Vercel); the web origin must be a trusted domain
    (`neon neon-auth domain list --project-id dry-art-85203173`). It uses Neon's shared Google credentials
    (development only).
  - Env vars and secrets live in `backend/.env`, `.env.local` and the Render dashboard or API only. Never print or commit them.
  - The demo runs Neon PostgreSQL and Upstash Redis (`SAHAY_REDIS_URL`, a `rediss://` URL; Render also sets
    `SAHAY_REDIS_SOCKET_TIMEOUT_S=2.0` and `..._CONNECT_TIMEOUT_S=3.0`, because the 0.25 s default made `/readyz` fail
    from Render). It has no model server and no speech service (Gemini is hosted). Say so; do not claim them.
- Still ask before anything that costs money: `terraform apply`, image pushes, real messages.
- `web/AGENTS.md` overrides your Next.js memory. Read it before touching `web/`.

Import check: `cd backend && ../.venv/bin/python -c "import sahay.main"`.
Tests, when wanted: `cd backend && ../.venv/bin/pytest -q && ../.venv/bin/python -m evals.run_evals`.
`backend/.env` holds `SAHAY_DATABASE_URL` for Neon, so run tests as `SAHAY_DATABASE_URL= ../.venv/bin/pytest -q`; otherwise they use the live demo database.
For provider-backed evals, run on isolated SQLite with `SAHAY_DATABASE_URL=` and `SAHAY_REDIS_URL=`. The Gemini adapter reads `GEMINI_API_KEY` from the process environment. Load only that variable from `backend/.env` into the eval process. Check provider errors and offline fallback before reporting Gemini scores.
