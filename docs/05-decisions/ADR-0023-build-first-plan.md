# ADR-0023: Build-first plan; verification deferred

**Context.** The work plan made each phase wait on tests, eval gates, runtime checks and human sign-offs. Later phases could not start, and most open evidence needed people or paid infrastructure that is not available now (2026-11-29).
**Decision.** Phases are engineering-only: code, architecture, system design, library installs, model serving and training, infrastructure code. An item is `BUILT` when written and wired. Tests, evals, runtime checks and sign-offs move to [../10-production-plan/deferred.md](../10-production-plan/deferred.md) and block no phase.
**Alternatives.** Keep the gates; keep tests per item but drop only the human gates.
**Consequences.** + All phases can proceed, in parallel. − Behaviour of new code is unverified and regressions can build up unnoticed. − `BUILT` supports no clinical, legal, performance or production claim; the deferred list is still required before real users. The CI workflow and eval gate (ADR-0008, ADR-0020) are unchanged and may report failures that no longer stop a phase. Product safety behaviour (deterministic triage, write confirmation, scoped consent) is unaffected.

**Update 2026-12-11.** Applies to phases A to D. For phases E and F the owner requires a passing test, and a real
browser check for anything user-visible, before `BUILT`.
