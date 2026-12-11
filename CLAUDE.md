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
- Still ask before anything that costs money: `terraform apply`, image pushes, real messages.
- `web/AGENTS.md` overrides your Next.js memory. Read it before touching `web/`.

Import check: `cd backend && ../.venv/bin/python -c "import sahay.main"`.
Tests, when wanted: `cd backend && ../.venv/bin/pytest -q && ../.venv/bin/python -m evals.run_evals`.
