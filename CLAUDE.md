# CLAUDE.md — Sahay

Work plan: **`docs/10-production-plan/`** (start at `README.md`). **Build-only since 2026-11-29** (ADR-0023).
Rules for agents are in `AGENTS.md` and `docs/10-production-plan/agent-protocol.md`. They apply to Claude too.

Short version:
- Build the `TODO` items in the phase files (A Core, B Models, C Platform, D Features), batch by batch.
- No test-writing, test runs, eval gates, `verify.sh`, human decisions or sign-offs are needed to finish an item or move on.
- An item is `BUILT` when the code is written, wired in, and the app still imports (web: `npm run build`).
- Never report something as tested, verified, measured or approved when it was not.
- Keep product safety behaviour intact: deterministic emergency triage, write confirmation, scoped consent.
- The working tree has uncommitted work. No `git add .`, no commits unless the user asks.
- Ask before anything that costs money or leaves the machine.
- `web/AGENTS.md` overrides your Next.js memory. Read it before touching `web/`.

Import check: `cd backend && ../.venv/bin/python -c "import sahay.main"`.
Tests, when wanted: `cd backend && ../.venv/bin/pytest -q && ../.venv/bin/python -m evals.run_evals`.
