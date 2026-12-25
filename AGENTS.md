# AGENTS.md: rules for any coding agent

Sahay is a healthcare care assistant. Backend: `backend/sahay`. Web: `web/`. Infrastructure design: `infra/terraform`. CI: `.github`.

## A change is done when
1. It is wired in, and it has a test that fails without it.
2. The tests, `ruff`, `mypy` and the offline eval gate pass. For the web: `tsc`, unit tests and the build.
3. If a person can see it, somebody used it in a real browser.
4. The document that describes it is correct.

If something needs a key, an account, hardware or a person, say so. Do not mock it and call it done.

## Product safety: never weaken these
- The fixed emergency rules run first. A model check can add an emergency, never remove one. If it fails, the reply shows the helplines.
- A write waits for a clear yes, and runs once.
- `user_id` comes from the signed session, never from the message or the model.
- Family records need a scoped consent that ends. If in doubt, access is refused.
- Medicine safety comes from the database. Unknown coverage is never called safe.
- No message text, phone number or health data in logs.

## Honesty
- Do not write "tested", "verified" or "measured" when it was not. Do not invent a number.
- A real-model score needs its date, model, number of cases and number of failed calls. A fallback answer is not a pass.
- Do not tune on `heldout.yaml`. Do not delete tests, eval sets or `backend/evals/baseline.json`.

## Working rules
- Two long-lived branches: `main` (deployed) and `development`. Make one branch for each change from `development` and merge it back. When the work is complete, merge `development` into `main` and deploy.
- Stage by path. Never commit a secret.
- Do not run `git stash`, `git reset` or `git checkout -- .` over somebody's uncommitted work.
- Ask before a deploy, a merge to `main`, a database migration, or anything that costs money.
- Read `web/AGENTS.md` before you touch `web/`.
- When the owner says "update resume_sahay", follow "Update steps" in `docs/09-interview/resume_sahay.md`.

## Commands
```bash
cd backend
SAHAY_DATABASE_URL= SAHAY_REDIS_URL= ../.venv/bin/pytest -q
../.venv/bin/ruff check sahay tests evals && ../.venv/bin/mypy sahay
SAHAY_DATABASE_URL= SAHAY_REDIS_URL= ../.venv/bin/python -m evals.run_evals
cd ../web && npx tsc --noEmit && npm test && npm run build
```
The blank URLs matter: without them a local `.env` can point the tests at a live database.
