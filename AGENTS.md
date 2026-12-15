# AGENTS.md — rules for Codex and any coding agent

Read this file first. It is short on purpose.

## What you work on
Sahay: healthcare care assistant. Backend `backend/sahay`, web `web/`, infra `infra/terraform`, CI `.github`.
Work is planned in **`docs/10-production-plan/`**. Start at its `README.md`.
The plan is **build-only** since 2026-11-29 (ADR-0023), for phases A to D.

**Phases E and F (owner rule, 2026-12-11) override rules 3 and 4:** an item is `BUILT` only when it is wired in, has a
passing test and, if a user can see it, has been used in a real browser. If it needs a key, account, hardware or a
person, mark it `BLOCKED` with the exact thing needed. Never mock it and call it done.

## Rules
1. Read `docs/10-production-plan/agent-protocol.md` before you edit anything.
2. Build the `TODO` items in the phase files, batch by batch. Phases may run in parallel when edits do not collide.
3. Do not wait for, or require: tests, test runs, eval gates, `verify.sh`, runtime checks, human decisions or sign-offs.
4. An item is `BUILT` when the code is written, wired in, and the app still imports (web changes: `npm run build`).
5. Update `tracker.md` and any doc that describes what you changed. Use `SKIPPED` with a reason if you cannot build something, then continue.
6. No stubs. No new `TODO`, `FIXME`, `NotImplementedError`, or empty `pass`.
7. Never claim something is tested, verified, measured or approved when it is not. Do not invent numbers.
8. Do not weaken product safety: deterministic emergency triage, write confirmation, session-derived `user_id`, scoped consent, no health data in logs.
9. Do not delete existing tests, eval sets or `backend/evals/baseline.json`.
10. Commits, pushes, merges to `main`, stale-branch cleanup (archive each as a tag first) and free demo deploys (Vercel web, Render API, Neon database) need no permission (owner rule, 2026-12-08). Keep the live URLs current with `main` and run new migrations on Neon (owner rule, 2026-12-15; details in `CLAUDE.md`). Stage by path; never commit secrets. Do not run `git stash`, `git reset` or `git checkout -- .` over uncommitted work.
11. Ask before anything that costs money (`terraform apply`, image push, real messages). The GPU is shared: do not stop other processes.

## Commands
```bash
cd backend && ../.venv/bin/python -c "import sahay.main"  # import check
cd web && npm run build                                   # web build (see web/AGENTS.md first)
cd backend && ../.venv/bin/pytest -q                      # optional
cd backend && ../.venv/bin/python -m evals.run_evals      # optional
```

## Web
`web/AGENTS.md` has Next.js rules that override your memory. Read it before you touch `web/`.
