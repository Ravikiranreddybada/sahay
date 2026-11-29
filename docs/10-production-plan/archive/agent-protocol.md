# Agent Protocol — how to do a work order without faking it

For Codex, Claude Code, or any agent. Plain rules. A script checks them.

## Why this file exists
Agents tend to say "done" when they are not. They invent test output. They skip hard parts.
So **done is decided by `verify.sh`, not by the agent.** Your words do not count. The check counts.

## The loop (follow in order)

**Test cadence: once per phase, not once per ID.** The slow checks (`pytest -q` full suite,
`python -m evals.run_evals`) run only at the end of a phase, after all its IDs are built — not
after every single ID. The fast, per-ID test (steps 4-5-7 below) still runs for every ID; it is
what proves that one ID's own fix is real. Skipping the full suite between IDs trades "every
failure traces to one change" for "fewer slow runs." If a phase-end run fails, bisect by
re-running `verify.sh <ID>` for each ID in that phase, newest first, to find the break — do not
guess which one broke it.

Per ID, inside a phase:
1. **Pick** eligible work from `tracker.md`, prioritizing tracker order and respecting actual dependencies. Independent IDs may proceed in parallel with coordinated file ownership.
2. **Read** its work order in the phase file. Read it fully. Read `Files`, `Now`, `Target`, `Not in scope`.
3. **Check the audit.** Run the `Find:` grep. If `Now:` differs from the code, record the mismatch, inspect and test the existing behavior, and update the work order with the evidence before implementing any remaining gap. Do not guess or overwrite working behavior.
4. **Write the test first.** Use the exact test name from the work order (the name carries the ID, e.g.
   `test_p0a_...`). The script finds tests by that name.
5. **Run the test. It must FAIL.** Copy the failing output. If it passes before you changed code, the
   test is wrong. Fix the test.
6. **Write the fix.** Smallest change that makes the target true. Only files listed in the work order.
   Need another file? Write why in the report. Keep it small.
7. **Run the test. It must PASS.** Run `docs/10-production-plan/verify.sh <ID>` (fast, this ID only).
8. **Note the result** (failing-then-passing output) and move to the next ID in the same phase.
   Do not run the full suite or the eval gate yet.

Once every ID in the phase has cleared step 8, or you are stopping for the session:
9. **Run the whole suite**, then the eval gate, then `docs/10-production-plan/verify.sh GLOBAL`.
10. **Write one report per ID** (template below), using that ID's own step-7 output plus the
    shared phase-end GLOBAL output from step 9. Paste real output only.
11. **Continue** with the next requested phase or sub-order when dependencies permit. No per-item human review is required.

## Forbidden (the script catches most of these)
| Do not | Why | Caught by |
|---|---|---|
| Delete, skip, `xfail`, or weaken an existing test | Makes red look green | GLOBAL: baseline test list, added `skip` lines |

Existing tests may be adapted to intentional API changes while preserving their assertions and coverage; record the adaptation and evidence in the report.
| Edit the locked eval baseline or original golden/heldout/counterfactual sets, or change gate thresholds without explicit authorization | Moves the goal post | GLOBAL: immutable dataset hashes; tests and eval gate |
| Add `TODO`, `FIXME`, `NotImplementedError`, lone `pass` in new code | Stub that looks like work | GLOBAL: stub scan |
| Catch an exception and ignore it to silence a test | Hides the bug | Human review of the diff |
| Hard-code the value the test expects | Test passes, behavior is wrong | Work order lists a second test with a different input |
| Mock the thing you are testing | Proves nothing | Work order says what must be real |
| Claim runtime verification or expert sign-off without evidence | Static checks do not prove external behavior or professional decisions | Report and tracker evidence |
| Change `.env`, secrets, API keys, `.github/workflows` unless the order says so | Safety | Human review |
| Touch files not in `Files:` without saying why | Scope creep, conflicts with 50 unrelated edits | `git diff --stat` in report |
| `git add .`, `git commit`, `git stash`, `git reset`, `git checkout -- .` | Tree has unrelated work | Do not run them |

## Executor types
| Type | Meaning | Who can say "verified" |
|---|---|---|
| `LOCAL` | Provable with pytest, grep, or a local run | `verify.sh` prints `PASS` |
| `INFRA` | Needs `terraform plan/apply`, AWS, a staging stack, a real browser, or load | Whoever performs the runtime check, with actual evidence pasted in tracker. The script prints `STATIC-OK` at best. |
| `HUMAN` | Needs a doctor, a lawyer, a licence, or a business decision | Human only |
| `MIXED` | Has a LOCAL part and an INFRA/HUMAN part | Script `PASS` covers LOCAL part only. Tracker keeps `PARTIAL` until the remaining work is evidenced. |

## Dependency and blocking policy

`Depends` is an acceptance dependency, not permission to begin engineering. Open
runtime checks and human decisions must never prevent local builds, tests, code
review, debugging, interfaces, adapters, migrations, architecture documents, or
deployment templates from being implemented. Use configuration-disabled paths,
fixture data, mock external boundaries, and explicit interfaces where the final
provider or policy has not been selected.

- LOCAL prerequisites still control merge order when their API or schema is
  required. Independent work may proceed immediately.
- HUMAN and INFRA prerequisites gate production enablement and `DONE`, never the
  engineering work itself.
- A MIXED item with passing local checks is `PARTIAL`/`PASS-LOCAL` until external
  evidence arrives.
- A purely external action is `MANUAL` or `STATIC-OK`; it is not an engineering
  blocker.
- Use `BLOCKED` only when no safe, reversible, policy-neutral implementation can
  be produced. State the exact missing contract, not merely an open decision ID.

`run_evals.py` is verification code and may evolve with its tests. The locked
baseline and original eval datasets remain immutable; additive `golden_v2_*.yaml`
cases are allowed when marked `needs_review: true` where clinical review is
required. GLOBAL always runs the full suite and eval gate, and checks these
immutable inputs. Changing a threshold still requires explicit authorization.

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
Status claimed: DONE | PARTIAL | BLOCKED | MISMATCH (only with supporting evidence)
Files changed: <paste `git diff --stat -- <your files>` and list new files>
Failing test BEFORE fix (paste the last 15 lines of real output):
...
Passing test AFTER fix (paste real output):
...
verify.sh <id>: <paste the table row>
Full suite: <paste last 3 lines of pytest -q> (phase-end, shared across this phase's IDs)
Eval gate: <paste the line "GATE PASSED" or the failure> (phase-end, shared across this phase's IDs)
verify.sh GLOBAL: <paste the table> (phase-end, shared across this phase's IDs)
Not done / not verified: <list anything INFRA/HUMAN or anything you skipped. "None" only if true.>
Deviations from the work order: <list, or "None">
```
A report with missing sections, or output that does not match what the script prints, is rejected.

## Completion review
Agents may review completed work and update the tracker without waiting for human approval. Record the actual item and global check results, review the diff, and distinguish LOCAL completion from remaining external verification or expert decisions. A human may review or revise work at any time.

## When the audit is wrong
The audit is static reading and can be stale. Record the mismatch and relevant grep output, inspect and test current behavior, and update the work order based on evidence. Implement only remaining gaps and report any unresolved uncertainty as `BLOCKED`.

## Style for code you write
- Python 3.11/3.12. Type hints on public functions. Follow the file's existing style.
- Do not add new dependencies unless the work order says so. If it does, pin a version, update `pyproject.toml`.
- Comments say why, not what. No dead code. No commented-out code.
- Never log message bodies, phone numbers, or health data.
- New SQL migrations: next free number in `backend/migrations/` (currently `011`), plain SQL, idempotent.
