# AGENTS.md — rules for Codex and any coding agent

Read this file first. It is short on purpose.

## What you work on
Sahay: healthcare care assistant. Backend `backend/sahay`, web `web/`, infra `infra/terraform`, CI `.github`.
The production work is planned in **`docs/10-production-plan/`**. Start at its `README.md`.

## Hard rules (a check will verify them — you cannot talk your way past them)
1. Do ONE phase per session. Inside the phase, go ID by ID in tracker order.
2. Read `docs/10-production-plan/agent-protocol.md` before you edit anything.
3. Per ID: write the failing test first. Show it fail. Then fix. Show it pass. Then
   `docs/10-production-plan/verify.sh <ID>` must print `PASS` before you move to the next ID.
4. You are NOT done with a phase when you think you are done. Once every ID in the phase has its
   own `PASS`, run the full suite and the eval gate once, then `verify.sh GLOBAL` must print `PASS`.
   Paste the real output in your final report. Never write output you did not see.
5. Never edit, delete, skip or weaken an existing test. Never edit `backend/evals/baseline.json`,
   eval sets, or gate thresholds. A human does that.
6. No stubs. No new `TODO`, `FIXME`, `NotImplementedError`, or empty `pass` in code you touch.
7. Do not mark an item done in `tracker.md`. The human does that after re-running the check.
8. If the audit text does not match the code, stop. Write `MISMATCH:` with the grep output. Do not guess.
9. If you are blocked, write `BLOCKED:` and the reason. A blocked report is good. A fake "done" is bad.
10. Items typed `INFRA` or `HUMAN` can never be called verified by you. Write code and static checks only.
    Say plainly: "not verified at runtime".
11. The working tree has many unrelated uncommitted changes. Touch only files your work order lists.
    Do not run `git add .`, `git commit`, `git stash`, `git reset`, or `git checkout -- .`.

## Commands you will need
```bash
cd backend && ../.venv/bin/pytest -q                      # unit + integration tests
cd backend && ../.venv/bin/python -m evals.run_evals      # offline eval gate
docs/10-production-plan/verify.sh <ID>                    # check one work order
docs/10-production-plan/verify.sh GLOBAL                  # check nothing else broke
cd web && npm run build                                   # web build (see web/AGENTS.md first)
```

## Web
`web/AGENTS.md` has Next.js rules that override your memory. Read it before you touch `web/`.
