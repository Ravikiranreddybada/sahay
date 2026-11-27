# Phase 4 — Maturity (quarter 2+)

Goal: tidy the code, prove recovery, widen features, raise frontend quality.
Rules: [agent-protocol.md](agent-protocol.md). Fields: see [phase-0-deployable.md](phase-0-deployable.md).
Items here are lower risk but real. They include every P2/P3 bullet from the audit as its own ID.

Order: SE-1, SE-8, SE-9, P23-S, P23-SE, P23-R, P23-D, M-9, FE-1..FE-5, DR-1, DR-2, W-1.

---

## SE-1 — One repository interface instead of SQLite/Postgres pairs
- **Type:** LOCAL. **Depends:** P0-D, P0-B2. **Audit:** SE-1. **Files:** `backend/sahay/mcp_servers/store.py`, `backend/sahay/store/handoff.py`, `backend/sahay/obs/tracing.py`, `backend/sahay/channels/outbox.py`, `backend/sahay/channels/inbound_jobs.py`, new seed module `backend/sahay/mcp_servers/seed.py`, test `backend/tests/test_repository_contract.py`.
- **Target:** one interface per store; a contract test suite that runs the same assertions against SQLite and Postgres (Postgres skipped with a reason when `SAHAY_TEST_DATABASE_URL` is not set, but the SQLite half always runs). The Postgres domain store no longer subclasses the SQLite store. Seed and reset code lives in `seed.py` and is not importable from the prod entrypoints (import test).
- **Tests:** `test_se1_contract_suite_passes_on_sqlite`, `test_se1_contract_suite_passes_on_postgres` (skip allowed), `test_se1_prod_entrypoints_do_not_import_seed`.
- **Verify:** `verify.sh SE-1`.

## SE-8 — Split `main.py` into routers
- **Type:** LOCAL. **Depends:** SE-7. **Audit:** SE-8. **Files:** `backend/sahay/main.py` -> `backend/sahay/api/` (routers: chat, health_records, ops, channels, rights, auth, meta).
- **Target:** `main.py` only builds the app and includes routers (<= 150 lines). No route changes: OpenAPI output is identical (`/openapi.json` before and after compared; save the "before" file first).
- **Tests:** `test_se8_openapi_unchanged` (compare with a checked-in snapshot `backend/tests/snapshots/openapi.json` created BEFORE the refactor), `test_se8_main_is_small`.
- **Verify:** `verify.sh SE-8`. Existing API tests pass unmodified.

## SE-9 — Typed error hierarchy
- **Type:** LOCAL. **Depends:** SE-8. **Audit:** SE-9. **Files:** new `backend/sahay/errors.py`, `backend/sahay/main.py` or `api/` (exception handlers).
- **Target:** `SahayError` base; subclasses (`AuthError`, `ConsentError`, `BusyError`, `BudgetError`, `UpstreamError`, `ValidationError`) map to HTTP codes in one handler. Existing deliberate, commented `except Exception` blocks stay (audit says they are mostly intentional); replace only where the work order's report shows a real swallow.
- **Tests:** `test_se9_each_error_maps_to_expected_status`, `test_se9_unknown_error_is_500_without_internal_text`.
- **Verify:** `verify.sh SE-9`.

## P23-S — Remaining security items (audit section 4)
One test file `backend/tests/test_p23_security.py`. Each item is its own sub-ID. One per session.
- **P23-S1** `get_trace` verifies the principal synchronously on the loop. Fix: run in executor or async JWKS cache. Test `test_p23s1_get_trace_does_not_block_loop`.
- **P23-S2** (handled in S-5) backend JWKS discovery.
- **P23-S3** WhatsApp number -> account via `users.phone` with no ownership proof (SIM swap / recycled number can confirm writes via YES). Fix: first link needs OTP; confirm writes need a fresh nonce in the message or a web-confirm link. Test `test_p23s3_yes_from_unlinked_number_does_not_confirm_write`, `test_p23s3_recycled_number_requires_relink`. **HUMAN review** (H-5).
- **P23-S4** (handled in S-5) audience fallback and key collision.
- **P23-S5** `/readyz` is unauthenticated and returns component detail. Fix: public `/readyz` returns only ok/not-ok; detail needs ops auth or an internal port. Test `test_p23s5_readyz_public_has_no_component_detail`.
- **P23-S6** CORS always allows localhost origins. Fix: only in dev. Test `test_p23s6_cors_localhost_only_in_dev`.
- **P23-S7** SaMD/CDSCO wording in product text. **HUMAN** (H-6): regulatory advice. Agent only lists the user-visible claims in `docs/10-production-plan/regulatory-claims.md` (grep README, web copy, prompts for "diagnos", "treat", "prescri", "safe") with file and line; it changes no wording.
- **Verify:** `verify.sh P23-S` runs all `test_p23s` tests. Per-sub-item rows in tracker.

## P23-SE — Remaining software items
- **P23-SE1** `Settings().cors_origins` read at import time. Fix: read at app build. Test `test_p23se1_cors_origins_read_at_app_build`.
- **P23-SE2** App version hardcoded. Fix: single source from package metadata. Test `test_p23se2_version_matches_pyproject`.
- **P23-SE3** `/v1/meta` leaks the `dev_login` flag. Fix: omit for non-ops. Test `test_p23se3_meta_hides_dev_login_for_public`.
- **P23-SE4** List endpoints have `limit` but no cursor. Fix: keyset cursor on traces, handoffs, outbox lists. Test `test_p23se4_list_cursor_pages_without_overlap`.
- **P23-SE5** Model names and prices hardcoded. Fix: move to a config/YAML file loaded at startup, with a test that every model referenced in the router exists in it. Test `test_p23se5_all_router_models_have_prices`.
- **P23-SE6** No feature flags. Fix: tiny flag module (env/Redis backed) used by D-7 retention and M-5 `--ci-gate`. Test `test_p23se6_flag_default_off_and_override`.
- **Verify:** `verify.sh P23-SE`.

## P23-R — Remaining reliability items
- **P23-R1** Worker loop handles inbound, outbound and reminders in one loop; reminder sweep uses a blocking connection; any exception in `dispatch_once` or `sweep` ends the process. Fix: separate tasks with their own error isolation and backoff; process exits only on fatal config errors. Test `test_p23r1_sweep_exception_does_not_stop_dispatch`, `test_p23r1_reminder_sweep_non_blocking`.
- **P23-R2** Inbound is at-least-once: a crash after the reply is written but before `finish` re-runs the turn. Fix: idempotent reply write keyed by inbound message id, so a re-run finds the reply and skips. Test `test_p23r2_rerun_after_crash_does_not_send_second_reply`.
- **P23-R3** Outbox `mark_sent` after provider success can double-send on crash. Fix: document at-least-once in `docs/04-system-design/reliability-and-degradation.md`; use provider idempotency key (R-4). Test `test_p23r3_crash_between_send_and_mark_does_not_resend_with_same_key`.
- **Verify:** `verify.sh P23-R`.

## P23-D — Remaining data items
- **P23-D1** BM25 loops over every document per term. Fix: inverted index. Test `test_p23d1_bm25_results_equal_before_and_after` (golden fixture), `test_p23d1_bm25_not_linear_in_docs`.
- **P23-D2** Migration numbering gaps and no checksum: handled in SE-6; here just document the reserved range in `backend/migrations/README.md`. Test `test_p23d2_readme_lists_reserved_range`.
- **Verify:** `verify.sh P23-D`.

## M-9 — Prescription and lab PDF intake (vision/OCR)
- **Type:** MIXED (HUMAN: clinical and privacy). **Depends:** S-6, S-3, H-2. **Audit:** M-9. **Files:** new `backend/sahay/health/intake.py`, `backend/sahay/main.py` (upload route), `web/app/` (upload UI; read `web/AGENTS.md`), test `backend/tests/test_intake.py`.
- **Target:** upload -> VLM/OCR extraction -> a draft record shown to the user -> **human confirmation before anything is saved** to a health record. Extraction output never enters a record without confirmation. Files stored encrypted with retention (D-7). Size and type limits.
- **Tests:** `test_m9_extraction_is_draft_until_user_confirms`, `test_m9_unconfirmed_draft_never_in_health_record`, `test_m9_oversize_or_wrong_type_rejected`, `test_m9_pii_redacted_in_logs`.
- **Verify:** `verify.sh M-9`. Accuracy on real documents = human with a clinician (H-2).

## FE-1..FE-5 — Frontend quality
Read `web/AGENTS.md` first. Next.js here has breaking changes; read `web/node_modules/next/dist/docs/` guide for each feature. Ask the user before any browser test (Playwright/Chrome).
- **FE-1** Split `web/app/page.tsx` (about 700 lines) into components. Verify: `cd web && npx tsc --noEmit && npm run build` green; `verify.sh FE-1` checks `page.tsx` <= 250 lines.
- **FE-2** Unit tests with Vitest for the pieces with logic (confirm card, stream parser, scorecard). Add `vitest` pinned; `verify.sh FE-2` runs `npm test` and requires >= 10 tests passing.
- **FE-3** Playwright tests on the confirm-write path and the emergency path (**ask the user before running**; the agent may write the tests but only the user approves running them). `verify.sh FE-3` -> `MANUAL` until the user runs and pastes output.
- **FE-4** Accessibility audit (axe) and fixes: labels, focus order, contrast, live regions for streamed text. `verify.sh FE-4` -> `MANUAL`, evidence = axe report with 0 serious/critical.
- **FE-5** i18n (en, hi, plus Hinglish copy) and offline/reconnect states (pairs with SE-3). `verify.sh FE-5` greps a messages file for each locale and a test that every key exists in every locale.

## DR-1 — Disaster recovery drill
- **Type:** INFRA/HUMAN. **Depends:** I-1g. **Target:** Aurora Global (or documented alternative) failover drill, restore-from-snapshot drill, measured RPO/RTO written in `docs/04-system-design/reliability-and-degradation.md`. Agent writes the runbook only: `docs/10-production-plan/dr-runbook.md` with exact steps and the evidence table. `verify.sh DR-1` -> `MANUAL`.

## DR-2 — Chaos game days
- **Type:** INFRA/HUMAN. **Depends:** R-10, I-3. **Target:** scripted fault injection (Redis down, DB failover, LLM 5xx, MCP slow, WhatsApp 429). Agent may add LOCAL fault-injection tests (`test_dr2_...`) using the existing fakes; a real game day is human. `verify.sh DR-2` runs the LOCAL tests and prints `PARTIAL`.

## W-1 — Warehouse, feedback loop, prompt optimization
- **Type:** MIXED. **Depends:** M-8, D-7. **Target:** de-identified event export to a warehouse (privacy review H-3 first), weekly feedback triage, prompt optimization experiments gated by the eval harness. Agent writes the exporter with a de-identification test (`test_w1_export_has_no_direct_identifiers`) and a stub sink. `verify.sh W-1`.

## Phase 4 exit
LOCAL PASS; DR and chaos evidence in tracker; mTLS (S-12) done; frontend a11y evidence attached.
