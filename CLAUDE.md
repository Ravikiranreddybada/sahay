# CLAUDE.md — Sahay

Production work plan: **`docs/10-production-plan/`** (start at `README.md`).
Rules for agents are in `AGENTS.md` and `docs/10-production-plan/agent-protocol.md`. They apply to Claude too.

Short version:
- One phase per session. Inside the phase, go ID by ID.
- Per ID: failing test first, then fix, then `docs/10-production-plan/verify.sh <ID>` prints PASS.
- Once every ID in the phase passes its own `verify.sh <ID>`: run the full suite, the eval gate, and
  `verify.sh GLOBAL` once for the whole phase. Done = all of those print PASS.
- Never change existing tests, `backend/evals/baseline.json`, eval sets or gate thresholds.
- Items typed INFRA or HUMAN are never "verified" by an agent.
- The working tree has unrelated uncommitted changes. Touch only the files the work order lists. No `git add .`, no commits unless the user asks.
- `web/AGENTS.md` overrides your Next.js memory. Read it before touching `web/`.

Run: `cd backend && ../.venv/bin/pytest -q && ../.venv/bin/python -m evals.run_evals`.
