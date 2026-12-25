# Build Plan — Sahay

**Changed 2026-11-29 ([ADR-0023](../05-decisions/ADR-0023-build-first-plan.md)).** The plan is build-only.
No human decision, sign-off, runtime check, test run or evaluation blocks any phase.
Finish the code, wire it in, move to the next item.

Everything that used to gate progress is kept in [deferred.md](deferred.md). Do it when you want to, before real users.

## Phases

| Phase | File | What gets built | Open items | Needs |
|---|---|---|---:|---|
| A Core | [phase-a-core.md](phase-a-core.md) | Async stores, outbox and worker, privacy, safety and API | 0 (20 built 2026-11-29) | Nothing |
| B Models | [phase-b-models.md](phase-b-models.md) | Install ML libraries, serve models, wire them in, train | 0 | GPU (this machine has an L4) |
| C Platform | [phase-c-platform.md](phase-c-platform.md) | Terraform, CI/CD, runbooks | 0 | AWS apply is deferred |
| D Features | [phase-d-features.md](phase-d-features.md) | Document intake, reminders queue, warehouse export, Java MCP server, portfolio docs | 0 (8 built, SDE-2 skipped) | JDK 21 and Maven for the Java server |
| E Next level | [phase-e-next-level.md](phase-e-next-level.md) | Flaws found on 2026-12-10: safety, privacy, product, AI quality, proof | 8 blocked, 26 built | See the tracker for each dependency |
| F Standout | [phase-f-standout.md](phase-f-standout.md) | New features: photo records, outside MCP access, red-team report, reminders, voice, proof | 4 blocked, 10 built | See the tracker for each dependency |
| G Client platform | [phase-g-client-platform.md](phase-g-client-platform.md) | Client API keys, healthcare connections, report templates, staff accounts, scale | 21 open, 1 blocked | Starts with the demo; see the file for order |
| Built | [phase-built.md](phase-built.md) | Index of work already in the tree | 0 | - |

Status of every ID: [tracker.md](tracker.md). How to work: [agent-protocol.md](agent-protocol.md).
These build phases replace the old Phase 0-5.

## Order
A, B, C and D can run in parallel, one session each. Inside a phase, go batch by batch.

Only these links matter, because one piece of code needs another:

| Item | Needs first |
|---|---|
| M-9, W-1, P23-S8, SDE-10 (D) | The items listed against each one in the phase D file |
| SDE-5 (C) | P0-F (C) |
| SDE-12, SDE-13 (D) | Do last, so they describe what exists |

Shared files (`config.py`, `factory.py`, `agent/graph.py`, `api/_handlers.py`) are touched by A, B and D.
If sessions run in parallel, let one session at a time edit a shared file.

## Done means BUILT
An item is `BUILT` when:
1. the code is written,
2. it is wired into the app (a module nothing imports is not finished, unless it is a script or CLI),
3. new settings and libraries are recorded (`config.py`, dependency file, the matching doc),
4. the app still imports (`cd backend && ../.venv/bin/python -c "import sahay.main"`); for web changes, `npm run build`.

`BUILT` is not `tested`. Nothing in this plan claims that behaviour is verified.

## Prompt to paste (Codex or Claude)
```
Build every TODO item in docs/10-production-plan/<phase file>, batch by batch, in this session.
Read AGENTS.md and docs/10-production-plan/agent-protocol.md first.
Do not write tests, run the test suite, run evals, or wait for any human decision.
For each item: check the current code, build what is missing, wire it in, install libraries if needed,
confirm the app still imports, set the row in tracker.md to BUILT, and go to the next item.
If one item cannot be built here, write why in the tracker and continue.
At the end, list what you built and anything left.
```

## Before you start
The working tree holds a large amount of uncommitted work. Commit it on a branch first, so a bad build step is easy to undo.

## Other files here
| File | What it is |
|---|---|
| [deferred.md](deferred.md) | Testing, evals, runtime checks, sign-offs. Blocks nothing. |
| [human-decisions.md](human-decisions.md), [external-signoff.md](external-signoff.md) | Engineering defaults for open decisions. Build with the defaults. |
| [runtime-checks.md](runtime-checks.md) | Steps for the real-environment checks. |
| [verify.sh](verify.sh) | Old checker. Optional. Kept because `backend/tests/test_plan_verifier.py` runs it. |
| `locks.sha256`, `baseline-tests.txt`, `.snapshot-untracked.txt` | Inputs of `verify.sh`. |
| [bakeoff-results.md](bakeoff-results.md), [erasure-backup-gap.md](erasure-backup-gap.md) | Results template and disclosure note; tests read both. |
| [clinical-data-sources.md](clinical-data-sources.md), [regulatory-claims.md](regulatory-claims.md) | Reference notes. |
| [audit-v2-source.md](audit-v2-source.md), [sde-gaps-source.md](sde-gaps-source.md) | Where the work items came from. |
| [archive/](archive/) | The earlier verification-gated plan, for the original full specs. History only; its rules no longer apply. |
