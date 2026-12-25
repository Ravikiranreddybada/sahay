# Agent Protocol — build mode

> **Replaced on 2026-12-25 by [AGENTS.md](../../AGENTS.md).** This file is history: it explains how phases A to D were built. Tests, checks and
> permission before a deploy are needed now.

For Codex, Claude Code, or any agent. In force from 2026-11-29 to 2026-12-25.

## Goal
Turn every `TODO` row in [tracker.md](tracker.md) into working code, quickly.

## Loop, per item
1. Read the item in its phase file. The original full spec is in [archive/](archive/) if you need detail; ignore its test, verify and sign-off lines.
2. Look at the current code first. The item may be partly built. Do not overwrite working behaviour.
3. Build the missing part. Wire it into the app.
4. Install any library it needs, and record it (see Libraries).
5. Run the import check: `cd backend && ../.venv/bin/python -c "import sahay.main"`. Web changes: `cd web && npm run build`. Fix what breaks.
6. Update the docs that describe what changed. Set the tracker row to `BUILT` with a short note.
7. Go to the next item. No review or approval step.

## Not required
- Writing tests, running `pytest`, running evals, running `verify.sh`.
- Human decisions, clinical or legal sign-off, licence review. Use the defaults in [external-signoff.md](external-signoff.md).
- AWS apply, browser checks, load tests, game days, accuracy or latency measurements.

## Statuses
`TODO` -> `BUILT`. Use `SKIPPED` with a one-line reason when something cannot be built here
(for example a gated model download), then continue.

## Say only what is true
- Phases E and F are stricter (owner rule, 2026-12-11): `BUILT` needs a passing test and, if user-visible, a real
  browser check; use `BLOCKED` with the exact need. This overrides the build-only rules for those phases.
- `BUILT` means written and wired. Do not write "tested", "verified", "passing", "approved" or "production ready" unless that happened.
- Do not invent numbers: no accuracy, latency, cost or load figure that was not measured. Write "not measured".
- Synthetic data is fine for building and training. Label it synthetic. It is not clinical ground truth.

## Keep safety behaviour intact
These are product behaviour, not process. New code must not weaken them:
- Emergency triage stays deterministic and never calls a model.
- Write actions keep user confirmation and idempotency keys.
- `user_id` comes from the signed session; family records stay consent-scoped and fail closed.
- Medicine safety comes from the database; unknown coverage is never presented as safe.
- No message bodies, phone numbers or health data in logs.
- Anything that waits on a policy decision ships **disabled by default** (retention, proactive WhatsApp, cross-border minimisation).

## Workspace rules
- Commits, pushes, merges to `main`, stale-branch cleanup (archive each as a tag first) and free demo deploys (Vercel web, Render API, Neon database) need no permission, and the live URLs must be kept current with `main`, including new migrations on Neon (details in `CLAUDE.md`) (owner rule, 2026-12-08). Stage by path; never commit secrets. Do not run `git stash`, `git reset` or `git checkout -- .` over uncommitted work.
- Do not delete existing tests, eval sets or `backend/evals/baseline.json`. They are not required now; they are wanted later.
- Do not change `.env`, secrets or API keys. Never put a secret in code.
- Ask before anything that costs money: `terraform apply`, pushing images, sending messages.
- This GPU is shared. Do not stop processes you did not start.
- `web/AGENTS.md` overrides your Next.js memory. Read it before touching `web/`.

## Libraries
- App dependencies go in `backend/pyproject.toml`; regenerate `backend/requirements.lock`.
- Training and model-serving libraries go in separate environments (see [phase-b-models.md](phase-b-models.md), ML-0). They stay out of the API image.

## Code style
Python 3.11/3.12, type hints on public functions, follow the file's existing style.
No stubs, no `NotImplementedError`, no empty handlers that swallow errors.
New SQL migrations: plain, idempotent SQL; take the next free number in `backend/migrations/README.md`.

## End-of-session note
List: items built, libraries installed, settings added, items skipped and why.
