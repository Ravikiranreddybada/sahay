# Production Plan — Sahay (from audit v2)

This folder turns the production audit into small work orders that Codex or Claude can do one by one.
Every work order has a machine check. **A check decides if work is done. The agent does not.**

## Files
| File | What it is |
|---|---|
| [agent-protocol.md](agent-protocol.md) | Rules for agents. How to work, what is forbidden, report template. |
| [tracker.md](tracker.md) | One row per ID: status, type, dependencies, evidence. Update statuses from actual checks; retain PARTIAL for external evidence. |
| [verify.sh](verify.sh) | The checker. `verify.sh <ID>`, `verify.sh GLOBAL`, `verify.sh all`, `verify.sh lock`. |
| [phase-0-deployable.md](phase-0-deployable.md) | Make it deployable (days). |
| [phase-1-safe-to-launch.md](phase-1-safe-to-launch.md) | Safe to launch (weeks 1-4). |
| [phase-2-operable.md](phase-2-operable.md) | Operable (weeks 5-10). |
| [phase-3-quality-l4.md](phase-3-quality-l4.md) | Retrieval and model quality, L4 GPU (weeks 8-14). |
| [phase-4-maturity.md](phase-4-maturity.md) | Maturity (quarter 2+). |
| [phase-5-sde-proof.md](phase-5-sde-proof.md) | SDE / Amazon interview proof points: load test, Java rewrite, chaos tests, AWS deploy, CI/CD, data/RAG/cost metrics. |
| [runtime-checks.md](runtime-checks.md) | The 5 checks that need a real run (Terraform, browser, AWS). |
| [human-decisions.md](human-decisions.md) | Clinical, legal, licence and business decisions. No agent can do these. |
| [audit-v2-source.md](audit-v2-source.md) | The audit text (copy). Source of every work order in Phases 0-4. |
| [sde-gaps-source.md](sde-gaps-source.md) | The SDE/Amazon gap review (copy). Source of every work order in Phase 5. |

## Before you start (one time, human, 5 minutes)
1. **Save the starting point.** The working tree has ~50 unrelated uncommitted changes. Pick one:
   - Best: commit them yourself on a branch (`git switch -c plan-base && git add -A && git commit -m "snapshot before production plan"`).
   - Or run `docs/10-production-plan/verify.sh snapshot`. It stores the tree as a hidden ref. It does not touch your branch or files.
   Without one of these, the stub scan and test-edit scan cannot tell new changes from old.
2. Run `docs/10-production-plan/verify.sh lock`. This records a test-count floor and hashes for the immutable eval baseline/source sets. It does not lock verification code. Refresh it when the immutable inputs change under an approved plan.
3. Give the agent `AGENTS.md` (Codex reads it itself) or `CLAUDE.md` (Claude Code reads it itself).

## Recorded baseline (2026-11-22, before any work)
| Item | Value |
|---|---|
| `pytest -q` | **135 passed, 5 skipped** |
| `python -m evals.run_evals` | **GATE PASSED**. golden 78 cases, pass_rate 1.0, emergency_recall 1.0, cross_user_leak 0.0, counterfactual_consistency 1.0 over 141 runs, retrieval_mrr 0.9737 |
| `terraform`, `ruff` on this machine | not installed (INFRA checks cannot run here) |
`GLOBAL` fails if the test count drops, the eval gate fails, or a locked baseline/source set changes. Verification code can change when regression tests and the full eval gate pass; changing thresholds still needs explicit authorization.

## How to pick the next item
1. Open [tracker.md](tracker.md). Take the first `TODO` phase (all its rows' `Depends` are `DONE`).
2. Order inside a phase = order in the tracker. Phase 0 before Phase 1, and so on.
3. Give the agent the whole phase: *"Do all TODO IDs in docs/10-production-plan/phase-0-deployable.md, one by one. Follow agent-protocol.md — test cadence is once per phase."*
4. When the report comes back: run each `verify.sh <ID>` and one `verify.sh GLOBAL` yourself. Then flip the tracker rows.

Dependencies on HUMAN or INFRA evidence gate production acceptance, not local
engineering. Agents may build and verify policy-neutral code, adapters, tests,
architecture, and deployment templates before those decisions or runtime runs;
keep the tracker row `PARTIAL` until the external evidence exists.

## Prompt to paste (works for Codex and Claude)
```
Do every TODO work order in docs/10-production-plan/<phase file>, in tracker order, in this session.
First read AGENTS.md and docs/10-production-plan/agent-protocol.md.
Per ID: write the failing test first, show it fail, fix it, show it pass, run
docs/10-production-plan/verify.sh <ID> and paste the real output. Then move to the next ID.
Only after every ID in the phase has its own PASS: run the full suite, the eval gate, and
verify.sh GLOBAL once, and paste that real output too.
Do not mark anything done. Do not touch IDs outside this phase. If the code does not match the
audit for an ID, write MISMATCH for that ID and move on (or stop if it blocks later IDs).
If blocked on an ID, write BLOCKED and why, and move on.
```

## Status words
`TODO` -> `READY-FOR-CHECK` (agent says finished) -> `DONE` (human ran the check) | `PARTIAL` (LOCAL part done, INFRA/HUMAN part open) | `BLOCKED` | `MISMATCH`.

## Order at a glance
Phase 0: P0-A, S-1 check, P0-B, R-12, I-1, I-7, then the runtime checks.
Phase 1: P0-C, P0-D, P0-F, P0-E, R-1..R-7, D-1..D-3, D-5..D-7, S-2..S-4, S-7..S-9, M-3, M-4.
Phase 2: logs, metrics, deadlines, bulkheads, degradation, SSE, shutdown, cache and index fixes, auth lifecycle, budgets, hardening.
Phase 3: GPU stack, reranker, pgvector, local model lane, eval growth.
Phase 4: clean-up, chaos, document intake, mTLS, frontend quality.
Phase 5: load test, Java MCP server, chaos tests, real AWS deploy, CI/CD, data/RAG/cost metrics, README, DSA notes.
Dependencies are in the tracker. Follow them. For example P0-D comes before D-9 and R-7, P0-C before R-8.
SDE-12 (README for interviewers) comes last in Phase 5 — it should report real numbers, not placeholders.

## Research additions (2026-11-27, not from audit-v2)
Datasets, model roles (voice, guardrail, normalizer), and system-design gaps found by ECC agent research, done for the interview-proof-point goal (Phase 5): `M-10..M-16` in phase 3, `S-13..S-15`, `R-14` in phase 2, `S-16`, `S-17`, `P23-S8`, `DR-3` in phase 4, `H-9`, `H-10` in human-decisions. Same rules apply as audit items: a check decides if work is done.

## What this plan does not do
It does not run Terraform, deploy, load test, pen-test, or give clinical or legal sign-off.
Those are `INFRA` and `HUMAN` items. The plan tells you exactly what proof to collect.
