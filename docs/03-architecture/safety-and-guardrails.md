# Safety and Guardrails

| Layer | Where | Mechanism | Test |
|---|---|---|---|
| Emergency triage | `guard_in` (first) | Regex red flags (English, Hinglish, Hindi, Telugu, Tamil) with negation and paperwork/long-past handling; a match never waits for a model | eval gate: emergency recall = 100%; `tests/test_phase_e_safety.py`; `python -m evals.emergency_report` |
| Second look | `guard_in`, only when the rules find nothing and a model is configured | One short model call that can only raise urgency; skipped offline and on any error or after 4 s | tests |
| Unsupported script | `guard_in` | Bengali, Gurmukhi, Gujarati, Odia, Tamil, Telugu, Kannada, Malayalam, Urdu text with no red flag gets "I can't understand this language yet" plus the 112 line | tests, browser |
| Self-harm | `guard_in` | Tele-MANAS 14416 + 112 message; negation never suppresses this category | tests |
| PII redaction | `guard_in` | Aadhaar (Verhoeff checksum), card (Luhn), PAN, phone, email, UPI → typed placeholders | unit tests |
| Prompt injection (direct) | `guard_in` | Weighted signal score; ≥ 0.5 → **read-only mode** (write tools removed) | eval cases |
| Prompt injection (indirect) | context assembly | `<data>` wrapping + instruction-line scrub on tool/KB text | unit tests |
| Authorisation | MCP hub | Injected `user_id`; ownership checks in every tool | tests: other user's order → not found |
| Medical boundary | prompt + verifier | Rule 4 + dosing-language detector in verifier | eval cases |
| Grounding | verifier | Fabricated citation / invented numbers & ids / ignored tool data | eval: grounded rate |
| Write safety | `confirm` node | `interrupt()` + explicit approval + idempotency; over WhatsApp, approval needs a fresh code bound to that action | tests |
| Interaction coverage | medicine tools, `finalize`, verifier | An unlisted pair or unknown medicine is **unknown**: the "check with a pharmacist or doctor" line is appended deterministically and reassurance is rejected | eval gate (existing cases) |
| Disclaimer gate (flag; on in the public demo) | before the graph | Non-emergency chat waits for acceptance; emergencies are never gated | browser: `web/e2e/demo-mode.spec.ts` |
| Abuse | API | Per-user token bucket; per-address limit on unauthenticated routes; WAF at edge 🧭 | tests |

No one is on call. An emergency or handoff opens a ticket that waits in the operations queue; in `demo` mode both
replies say so, after the unchanged 112 / 14416 instruction. A claimed or promised action ("I cancelled…", "I will stop
sharing…") with no confirmed write is rejected by the verifier, and the family member asked about is read from the user's
own words, not left to the model.

An optional model judge (`SAHAY_FAITHFULNESS_JUDGE`, off by default) checks that claims follow from the context after
the rule checks pass; see [eval-strategy.md](../06-evals/eval-strategy.md).

## Why rules, not a model, for triage
Recall must be 100% and must not depend on provider uptime. A false positive costs one line of
text; a false negative can cost a life. The model check is a second net and never replaces or
lowers the deterministic first net.

**How good is it really?** Not known yet. `evals/emergency_dev.yaml` (28 emergencies, 9 ordinary
messages) is caught 28/28 with no false alarm, but the rules were widened with those cases in view.
The same set against the first Phase E rules gave 6/28 with 3/9 false alarms. A set written by
someone who has not seen the rules, and a clinician's review, are still missing.

## Compliance notes (India) 🧭
- DPDP Act 2023: purpose limitation (we only process what the support task needs), redaction before
  third-party processing (LLM provider), configurable retention (job off by default; see
  [storage and data](../04-system-design/storage-and-data.md#retention-summary)), erasure and export across
  every member-keyed store.
- Data residency: run LLM via AWS Bedrock in ap-south-1 (Mumbai) where available for PHI-bearing flows.
- Audit: every write tool call is a span with user, args, idempotency key and result; family-record access and
  consent changes are also in the append-only `access_audit` table.
