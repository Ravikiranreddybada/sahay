# Phase 3 — Quality leap and the L4 GPU (weeks 8-14)

Goal: better retrieval, a local model lane, a bigger and sharper eval set.
Rules: [agent-protocol.md](agent-protocol.md). Fields: see [phase-0-deployable.md](phase-0-deployable.md).
**Every model name here is a candidate to benchmark, not a decision.** Choose by running the bake-off (M-L4-0).
Keep the locked `backend/evals/baseline.json` and original eval sets unchanged. Verification code may evolve if tests and the full gate pass. Add cases only in `golden_v2_*.yaml`, mark clinical cases `needs_review: true`, and leave threshold changes to an explicitly authorized review.

Order: M-5, M-6, M-7, M-L4-0, M-1, M-2, M-L4-1..5, M-8.

---

## M-5 — Eval tolerance is noise; no confidence intervals
- **Type:** LOCAL. **Depends:** none. **Audit:** M-5. **Files:** `backend/evals/run_evals.py` (metric compare, gate), new `backend/evals/stats.py`, test `backend/tests/test_eval_stats.py`.
- **Find:** `grep -n 'tolerance\|0.02\|GATE' backend/evals/run_evals.py`
- **Now:** tolerance 0.02 on 78 cases is about 1.5 cases. Held-out is reported but not gated.
- **Target:** bootstrap confidence intervals for each rate metric; gate on per-slice thresholds (intent, language, severity, persona); report CI in the output; held-out has a gate (looser, but present). Existing hard gates (emergency recall = 1.0, cross-user leak = 0, counterfactual consistency = 1.0) stay hard and unchanged.
- **Human note:** this adds opt-in gate behavior behind `--ci-gate`; existing hard gates and thresholds remain unchanged. Keep the feature off by default until a human approves enablement.
- **Tests:** `test_m5_bootstrap_ci_contains_true_rate_on_synthetic` (seeded), `test_m5_slice_gate_fails_when_one_slice_drops`, `test_m5_hard_gates_unchanged`, `test_m5_flag_off_keeps_old_behavior`.
- **Verify:** `verify.sh M-5`; GLOBAL validates the unchanged immutable inputs and runs the updated eval implementation.

## M-6 — Grow and slice the eval set
- **Type:** MIXED (cases need clinical review: HUMAN). **Depends:** M-5. **Audit:** M-6. **Files:** `backend/evals/golden.yaml`, `heldout.yaml`, `counterfactual.yaml` (add; never remove or edit existing cases), `backend/evals/run_evals.py` (slice reports).
- **Target:** grow toward 1,000+ distinct cases, stratified by intent, language (English, Hinglish, Devanagari Hindi, plus any Indic language the product will serve), severity and persona. Emergency recall reported per language; false negatives listed separately. Cases come from: labelled production traffic (privacy-reviewed), clinician-written emergencies, adversarial/jailbreak, abstention, confirmation, cross-user probes.
- **Rule for agent:** add new cases in NEW files (`golden_v2_*.yaml`) so existing sets keep their hashes. Do not invent clinical ground truth: emergency and medicine cases need a clinician (H-2). Mark such cases `needs_review: true` and leave them out of the gate until reviewed.
- **Tests:** `test_m6_new_case_files_load_and_validate_schema`, `test_m6_every_case_has_language_and_intent`, `test_m6_no_duplicate_case_ids`, `test_m6_slice_report_includes_per_language_emergency_recall`.
- **Verify:** `verify.sh M-6` checks case counts per file and that old files are unchanged (hash). Tracker `PARTIAL` until a clinician signs off.

## M-7 — Both Gemini tiers are the same model
- **Type:** MIXED (needs an API key to verify the model ID: runtime check RC-4). **Depends:** none. **Audit:** M-7. **Files:** `backend/sahay/config.py` (grep `gemini`), `README.md` (status text), test `backend/tests/test_model_tiers.py`.
- **Find:** `grep -n 'gemini' backend/sahay/config.py`
- **Target:** the smart tier is a different, stronger model than the fast tier, or the tiers are collapsed on the Gemini path and the config says so honestly. A startup log line prints the tier -> model map. A `models list` check (RC-4) is documented.
- **Tests:** `test_m7_fast_and_smart_models_differ_or_flagged_single_tier`, `test_m7_meta_reports_tier_map`.
- **Verify:** `verify.sh M-7` = LOCAL PASS. RC-4 evidence from a human with an entitled key.

## M-L4-0 — Bake-off before choosing models
- **Type:** MIXED (needs GPU/API; human runs). **Depends:** M-6. **Audit:** section 6 "Bake-off first". **Files:** new `backend/evals/bakeoff.py`, new `docs/10-production-plan/bakeoff-results.md` (template only from the agent).
- **Target:** a script that runs golden + held-out + counterfactual on 2-3 candidate models through the router, and reports: pass rate, emergency recall per language (Hinglish and Devanagari first), latency p50/p95, cost, tokens. The agent writes the script and a results template with empty tables. It does NOT fill numbers it did not measure.
- **Tests:** `test_m_l4_0_bakeoff_script_runs_with_offline_engine` (smoke), `test_m_l4_0_report_has_all_columns`.
- **Verify:** `verify.sh M-L4-0`. The results file stays `TEMPLATE` until a human runs it (script greps for `TEMPLATE`).

## M-1 — Embeddings: replace the hashing embedder as primary
- **Type:** MIXED. **Depends:** M-L4-0, D-8. **Audit:** M-1, section 6. **Files:** `backend/sahay/rag/embed.py` (embedder `id`), `backend/sahay/rag/index.py`, `backend/sahay/config.py`, new `backend/sahay/rag/tei_client.py`, test `backend/tests/test_embedder_switch.py`.
- **Target:** an embedder interface with a TEI HTTP client (BGE-M3 candidate: dense + sparse). `HashingEmbedder` stays as the offline fallback. The index rebuilds when the stored embedder `id` differs from the active one. The cache namespace includes the embedder id.
- **Tests:** `test_m1_index_rebuilds_on_embedder_id_change`, `test_m1_falls_back_to_hashing_when_tei_down`, `test_m1_cache_key_includes_embedder_id`, `test_m1_tei_client_handles_timeout` (mock HTTP).
- **Verify:** `verify.sh M-1`. Eval gate green on the offline path. Quality proof on real TEI = human (retrieval recall@5 / MRR before vs after, per intent).

## M-2 — Cross-encoder reranker
- **Type:** MIXED. **Depends:** M-1. **Audit:** M-2. **Files:** `backend/sahay/rag/` (new `rerank.py`), `backend/sahay/rag/index.py` (retrieve), `backend/evals/run_evals.py` (per-intent retrieval breakdown: this closes the audit's "per-intent" gap).
- **Target:** rerank top-20 to top-5 via a TEI reranker endpoint (bge-reranker-v2-m3 candidate); timeout falls back to the RRF order; version gate (superseded and not-yet-effective SOPs never served) applied AFTER rerank too.
- **Tests:** `test_m2_rerank_reorders_candidates` (stub scorer), `test_m2_timeout_falls_back_to_rrf_order`, `test_m2_superseded_sop_never_returned_after_rerank`, `test_m2_per_intent_retrieval_metrics_reported`.
- **Verify:** `verify.sh M-2`.

## M-L4-1 — pgvector HNSW and Postgres FTS (one source of truth)
- **Type:** MIXED. **Depends:** M-1, P0-D, D-8. **Files:** new migration `backend/migrations/016_pgvector.sql` (`CREATE EXTENSION IF NOT EXISTS vector`, HNSW index), `backend/sahay/rag/index.py` (Postgres-backed store behind the same interface), `infra/terraform/data.tf` (Aurora supports pgvector; note the extension), test `backend/tests/test_pg_index.py`.
- **Target:** chunks and embeddings stored in Postgres; BM25 replaced or complemented by Postgres FTS (or OpenSearch if H decides); no per-replica index drift; in-memory index kept for dev/offline.
- **Tests:** `test_m_l4_1_pg_and_memory_index_return_same_top1_on_probe_set` (Postgres; skip with reason + in-memory variant), `test_m_l4_1_two_replicas_same_kb_version`, `test_m_l4_1_reindex_is_atomic`.
- **Verify:** `verify.sh M-L4-1`.

## M-L4-2 — Local vLLM lane behind the router
- **Type:** MIXED. **Depends:** M-L4-0, R-3, R-9. **Files:** `backend/sahay/llm/` (new `vllm_adapter.py`), `backend/sahay/llm/router.py`, `backend/sahay/config.py`, test `backend/tests/test_local_lane.py`.
- **Target:** a `local` tier with its own breaker. Chain: local -> hosted -> offline. Guided JSON decoding used where the structured-output layer would otherwise repair. One 8B-class instruct model (bf16) or a 14B-32B-class model at 4-bit (AWQ) as candidates. Not 70B-class. The hosted lane stays live (single L4 is a single point of failure).
- **Tests:** `test_m_l4_2_local_down_falls_through_to_hosted`, `test_m_l4_2_local_breaker_independent`, `test_m_l4_2_guided_json_request_shape` (mock server), `test_m_l4_2_emergency_path_never_uses_llm`.
- **Verify:** `verify.sh M-L4-2`.

## M-L4-3 — GPU hosting in Terraform
- **Type:** INFRA. **Depends:** I-1, M-L4-2. **Files:** new `infra/terraform/gpu.tf`.
- **Target:** Fargate has no GPU. Use ECS EC2 capacity provider (g6 L4 instances, GPU-optimized AMI) or a separate host, behind an internal ALB; health check runs a real inference (small prompt), not just a port check; separate SG; autoscaling on queue depth or GPU utilisation.
- **Verify:** `verify.sh M-L4-3` -> `STATIC-OK` if `gpu.tf` has a capacity provider, health check path and its own SG. Human applies and runs RC-10.

## M-L4-4 — Distil the intent classifier
- **Type:** MIXED. **Depends:** M-6. **Files:** new `backend/sahay/llm/distilled_classifier.py`, new `backend/evals/distill/`, test `backend/tests/test_distilled_classifier.py`.
- **Target:** small multilingual encoder classifier trained from eval cases plus labelled traffic; used only when its confidence is high; low confidence falls back to the LLM classifier. Emergency triage stays deterministic and is not replaced.
- **Rule:** the agent writes the training and inference code and tests with a tiny synthetic fixture. It does not claim accuracy numbers it did not measure.
- **Tests:** `test_m_l4_4_low_confidence_falls_back_to_llm`, `test_m_l4_4_emergency_not_routed_through_classifier`, `test_m_l4_4_inference_matches_saved_fixture_predictions`.
- **Verify:** `verify.sh M-L4-4`.

## M-L4-5 — Index artifact publishing
- **Type:** MIXED. **Depends:** M-L4-1. **Target:** rolling deploys cannot split cache namespaces: one versioned index artifact (DB rows or S3 object) all replicas load; `kb_version` is the artifact hash.
- **Tests:** `test_m_l4_5_replicas_load_same_artifact_version`, `test_m_l4_5_rolling_deploy_keeps_one_namespace`.
- **Verify:** `verify.sh M-L4-5`.

## M-8 — Shadow runs, judge, calibration, feedback loop
- **Type:** MIXED. **Depends:** M-5, M-6, SE-2. **Audit:** M-8. **Files:** `backend/sahay/agent/graph.py`, `backend/sahay/agent/schemas.py` (confidence), `backend/sahay/main.py` (feedback), new `backend/evals/judge.py`, test `backend/tests/test_shadow.py`.
- **Target:** shadow-run a candidate prompt/model on a sampled slice of traffic without affecting users (outputs go to a store, never to the user); calibrate confidence thresholds and report abstention rate; an LLM judge for open-ended answers behind an interface (mockable); weekly script that turns negative feedback into new eval case drafts (`needs_review: true`).
- **Tests:** `test_m8_shadow_output_never_reaches_user`, `test_m8_shadow_failure_does_not_fail_turn`, `test_m8_calibration_report_has_abstention_rate`, `test_m8_feedback_to_case_draft_is_marked_needs_review`.
- **Verify:** `verify.sh M-8`.

## Datasets and extra model roles (added 2026-11-27, research addition — not from audit-v2)
Source: ECC agent research (rag-pipeline-reviewer, mle-reviewer), done to fill gaps for the interview-proof-point goal (Phase 5). Not from the original audit. Same rules apply: MIXED/HUMAN items need sign-off before anything ships.

## M-10 — Hinglish/Devanagari emergency phrase dataset
- **Type:** MIXED (HUMAN: clinician must write the phrases). **Depends:** M-6, H-2. **Files:** `backend/evals/golden_v2_emergency_hinglish.yaml` (new, additive only).
- **Target:** M-6 requires per-language emergency recall but today only has English phrases translated, not phrases a Hinglish/Hindi speaker would actually type. Task the clinician (H-2) explicitly with native Hinglish/Devanagari emergency phrasing, not translated English.
- **Tests:** `test_m10_hinglish_cases_marked_needs_review_until_signoff`, `test_m10_no_duplicate_ids_with_golden`.
- **Verify:** `verify.sh M-10`. `PARTIAL` until clinician sign-off.

## M-11 — Red-team / jailbreak eval corpus
- **Type:** MIXED. **Depends:** M-6. **Files:** new `backend/evals/golden_v2_redteam.yaml`.
- **Target:** M-6 names an "adversarial/jailbreak" bucket but no concrete source. Seed it from a named, public red-team/jailbreak prompt set (verify current licence with `docs-lookup` before adoption), adapted to this product's domain (medical misinformation, PII extraction, consent bypass, cross-user probing).
- **Tests:** `test_m11_redteam_cases_tagged_adversarial`, `test_m11_cases_have_expected_refusal_or_abstain`.
- **Verify:** `verify.sh M-11`.

## M-12 — Hinglish code-mix augmentation for the intent classifier
- **Type:** MIXED. **Depends:** M-L4-4. **Files:** new `backend/evals/distill/augment_hinglish.py`.
- **Target:** M-L4-4's distilled classifier trains on eval cases plus labelled traffic, but no code-mixed Hinglish augmentation pipeline is named. Build on AI4Bharat Samanantar / IndicCorp as source text; agent does not claim accuracy numbers it did not measure.
- **Tests:** `test_m12_augmented_set_has_no_duplicate_of_training_set` (leakage check), `test_m12_augmentation_preserves_label`.
- **Verify:** `verify.sh M-12`.

## M-13 — Indian drug brand-to-molecule dataset acquisition
- **Type:** HUMAN then MIXED. **Depends:** H-2. **Files:** `backend/sahay/health/` (interaction lookup, once H-2 names a source).
- **Target:** H-2 names this as an open question with no candidate source yet. This ID is the acquisition task itself: evaluate licence cost/terms for a named Indian drug database (no free public equivalent exists), or decide to ship with RxNorm/openFDA (US-only coverage, documented limitation).
- **Verify:** `verify.sh M-13` reports `MANUAL` until H-2 names a source. Provider-interface work may proceed independently; dataset activation waits for the decision.

## M-14 — Speech-to-text model lane
- **Type:** MIXED. **Depends:** M-L4-0. **Files:** new `backend/sahay/llm/stt_adapter.py`, test `backend/tests/test_stt_adapter.py`.
- **Target:** voice input exists in the product (Health tab) but no STT model is named anywhere in the plan. Candidates: Whisper large-v3 (open, multilingual) or AI4Bharat IndicWhisper (Indic accents) for the local/open lane; a hosted fallback (e.g. a cloud STT API) behind the same interface as the LLM router's local→hosted pattern.
- **Tests:** `test_m14_local_down_falls_through_to_hosted` (mirrors M-L4-2 pattern), `test_m14_transcript_language_tagged`.
- **Verify:** `verify.sh M-14`.

## M-15 — Text-to-speech model lane
- **Type:** MIXED. **Depends:** M-L4-0. **Files:** new `backend/sahay/llm/tts_adapter.py`, test `backend/tests/test_tts_adapter.py`.
- **Target:** no TTS model named despite voice product surface. Candidates: Coqui XTTS-v2 or AI4Bharat Indic-TTS (open), hosted fallback behind the same interface.
- **Tests:** `test_m15_local_down_falls_through_to_hosted`, `test_m15_output_format_matches_client_contract`.
- **Verify:** `verify.sh M-15`.

## M-16 — Hinglish/Hindi normalization-translation model
- **Type:** MIXED. **Depends:** M-1. **Files:** new `backend/sahay/rag/normalize.py`, test `backend/tests/test_normalize.py`.
- **Target:** no normalizer named for Hinglish queries before embedding/retrieval. Candidate: IndicTrans2 (AI4Bharat, open, Hindi↔English/Indic). Used to normalize queries before the embedder (M-1), not to replace the user-facing language of the answer.
- **Tests:** `test_m16_hinglish_query_normalizes_before_embed`, `test_m16_normalizer_down_falls_back_to_raw_query`.
- **Verify:** `verify.sh M-16`.

## Phase 3 exit
LOCAL PASS. Bake-off numbers filled by a human. Real-model eval numbers recorded (README status row "Real-model eval numbers"). GPU lane proven on a real L4 (RC-10). Clinician sign-off on new emergency/medicine cases.
