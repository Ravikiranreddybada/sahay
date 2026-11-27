# Agent Protocol — how to do a work order without faking it

For Codex, Claude Code, or any agent. Plain rules. A script checks them.

## Why this file exists
Agents tend to say "done" when they are not. They invent test output. They skip hard parts.
So **done is decided by `verify.sh`, not by the agent.** Your words do not count. The check counts.

## The loop (follow in order)
1. **Pick** one ID from `tracker.md` whose status is `TODO` and whose dependencies are `DONE`.
2. **Read** its work order in the phase file. Read it fully. Read `Files`, `Now`, `Target`, `Not in scope`.
3. **Confirm the audit is true.** Run the `Find:` grep. If the code does not match `Now:`, stop and
   write `MISMATCH:` + the grep output. Do not guess. Do not "fix" something that is not broken.
4. **Write the test first.** Use the exact test name from the work order (the name carries the ID, e.g.
   `test_p0a_...`). The script finds tests by that name.
5. **Run the test. It must FAIL.** Copy the failing output. If it passes before you changed code, the
   test is wrong. Fix the test.
6. **Write the fix.** Smallest change that makes the target true. Only files listed in the work order.
   Need another file? Write why in the report. Keep it small.
7. **Run the test. It must PASS.** Then run the whole suite. Then the eval gate.
8. **Run** `docs/10-production-plan/verify.sh <ID>` and `docs/10-production-plan/verify.sh GLOBAL`.
9. **Write the report** (template below). Paste real output only.
10. **Stop.** Do not start a second work order in the same session.

## Forbidden (the script catches most of these)
| Do not | Why | Caught by |
|---|---|---|
| Edit, delete, rename, skip, `xfail` an existing test | Makes red look green | GLOBAL: baseline test list, added `skip` lines |
| Edit `backend/evals/baseline.json`, eval YAML sets, or gate thresholds in `run_evals.py` | Moves the goal post | GLOBAL: file hashes |
| Add `TODO`, `FIXME`, `NotImplementedError`, lone `pass` in new code | Stub that looks like work | GLOBAL: stub scan |
| Catch an exception and ignore it to silence a test | Hides the bug | Human review of the diff |
| Hard-code the value the test expects | Test passes, behavior is wrong | Work order lists a second test with a different input |
| Mock the thing you are testing | Proves nothing | Work order says what must be real |
| Write "verified" for INFRA or HUMAN items | You have no AWS and no lawyer | Tracker: only human sets DONE |
| Change `.env`, secrets, API keys, `.github/workflows` unless the order says so | Safety | Human review |
| Touch files not in `Files:` without saying why | Scope creep, conflicts with 50 unrelated edits | `git diff --stat` in report |
| `git add .`, `git commit`, `git stash`, `git reset`, `git checkout -- .` | Tree has unrelated work | Do not run them |

## Executor types
| Type | Meaning | Who can say "verified" |
|---|---|---|
| `LOCAL` | Provable with pytest, grep, or a local run | `verify.sh` prints `PASS` |
| `INFRA` | Needs `terraform plan/apply`, AWS, a staging stack, a real browser, or load | Human, with evidence pasted in tracker. The script prints `STATIC-OK` at best. |
| `HUMAN` | Needs a doctor, a lawyer, a licence, or a business decision | Human only |
| `MIXED` | Has a LOCAL part and an INFRA/HUMAN part | Script `PASS` covers LOCAL part only. Tracker keeps `PARTIAL` until human proves the rest. |

For `INFRA`: write the code or Terraform, run `terraform fmt` / `validate` if the tool exists, and say in the
report: **"Not verified at runtime."** Never write "this fixes the 503" if you did not run it.
This machine may have no `terraform` or `ruff`. If the tool is missing, say so. Do not pretend.

## Test naming rule
Every new test function must start with `test_<id>_` where `<id>` is the ID in lower case, no dash.
`P0-A` -> `test_p0a_`, `R-12` -> `test_r12_`, `S-2` -> `test_s2_`, `SE-3` -> `test_se3_`.
The script runs `pytest -k "test_<id>_"`. Zero tests found = `FAIL`. Skipped-only = `FAIL`.
Put each work order's tests in the file the work order names (new file preferred).

## What "real" means for tests
- A test must fail when the bug is present. Show that it failed before the fix.
- Prefer real objects: real `fakeredis` with Lua (already a dev dependency), real SQLite, real Postgres
  if `SAHAY_TEST_DATABASE_URL` is set (see existing `tests/test_storage.py` for the pattern).
- Mock only the outside world (LLM provider, WhatsApp HTTP, AWS).
- Add at least two inputs for every rule: one that must pass, one that must fail.
- Tests must not need network, API keys, or AWS. Tests that need Postgres or Redis must skip with a clear
  reason when absent AND must also have an in-process variant that always runs.

## Report template (paste at the end of the session)
```
ID: <id>
Status claimed: READY-FOR-CHECK | BLOCKED | MISMATCH   (never "DONE")
Files changed: <paste `git diff --stat -- <your files>` and list new files>
Failing test BEFORE fix (paste the last 15 lines of real output):
...
Passing test AFTER fix (paste real output):
...
Full suite: <paste last 3 lines of pytest -q>
Eval gate: <paste the line "GATE PASSED" or the failure>
verify.sh <id>: <paste the table row>
verify.sh GLOBAL: <paste the table>
Not done / not verified: <list anything INFRA/HUMAN or anything you skipped. "None" only if true.>
Deviations from the work order: <list, or "None">
```
A report with missing sections, or output that does not match what the script prints, is rejected.

## Human review (30 seconds per item)
1. `docs/10-production-plan/verify.sh <ID>` -> must say `PASS` (or `STATIC-OK` for INFRA).
2. `docs/10-production-plan/verify.sh GLOBAL` -> must say `PASS`.
3. `git diff --stat` -> only the expected files.
4. Flip the tracker status yourself.
Spot check once in a while: revert the source change (not the test) and confirm the new test goes red.

## When the audit is wrong
The audit is static reading. It can be wrong. If `Now:` does not match the code, write `MISMATCH:` and stop.
A human updates the work order. This is a feature, not a failure.

## Style for code you write
- Python 3.11/3.12. Type hints on public functions. Follow the file's existing style.
- Do not add new dependencies unless the work order says so. If it does, pin a version, update `pyproject.toml`.
- Comments say why, not what. No dead code. No commented-out code.
- Never log message bodies, phone numbers, or health data.
- New SQL migrations: next free number in `backend/migrations/` (currently `011`), plain SQL, idempotent.
