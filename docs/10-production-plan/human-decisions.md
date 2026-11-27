# Human Decisions — clinical, legal, licence, business

No agent decides these. An agent that reaches one writes `BLOCKED: waiting for H-n` and stops that item.
Fill in the **Answer** and **Signed by / date**. Then the linked work order can finish.
Legal, regulatory (DPDP Act, CDSCO) and clinical items need qualified people. This file does not give advice.

## H-1 — Consent for family health records (S-4)
- **Question:** how does a non-self family member give, see, and revoke consent? OTP to their own phone? In-app? Paper?
- **Needs:** a lawyer who knows India's DPDP Act (consent manager rules, children and guardians).
- **Answer:** ____ **Signed by / date:** ____
- **Unblocks:** S-4.

## H-2 — Clinical data source and sign-off (P0-E, M-6, M-9)
- **Question:** which drug-interaction source (RxNorm/RxNav, openFDA, DrugBank licence, an Indian brand-to-molecule source)? Who signs off the curated tables, lab reference ranges (age/sex/pregnancy), and the emergency phrase list in each language?
- **Needs:** licence cost and terms read by a person; a named clinician.
- **Answer:** ____ **Signed by / date:** ____
- **Unblocks:** data part of P0-E; clinical cases in M-6; accuracy part of M-9.

## H-3 — Retention periods and DPDP purpose limitation (D-7, W-1)
- **Question:** how many days to keep traces, feedback, handoff packets, outbox, inbound dedup, idempotency, reminder logs? Any legal minimum (for example records that must be kept)? Erasure exceptions?
- **Needs:** legal input.
- **Answer (days per table):** traces ____ feedback ____ handoffs ____ outbox ____ inbound_seen ____ idempotency ____ reminder_log ____ access_audit ____
- **Signed by / date:** ____
- **Unblocks:** D-7 defaults, S-2 exceptions, W-1.

## H-4 — Cold trace path: build it or delete it (D-11)
- **Question:** keep the S3 parquet trace archive and SQS queues (then build the writer) or remove those Terraform resources?
- **Answer:** BUILD / REMOVE **Decided by / date:** ____
- **Unblocks:** D-11.

## H-5 — WhatsApp number ownership policy (P23-S3)
- **Question:** how do we prove a phone number belongs to the account (OTP at link time? re-verify every N days? extra confirm for write actions)?
- **Answer:** ____ **Decided by / date:** ____
- **Unblocks:** P23-S3.

## H-6 — Medical-device software (SaMD) and CDSCO wording (P23-S7)
- **Question:** is the product a medical device under Indian rules? What words may the product use ("assistant", "information", never "diagnose")?
- **Needs:** regulatory advice.
- **Answer:** ____ **Signed by / date:** ____
- **Unblocks:** copy changes listed in `regulatory-claims.md`.

## H-7 — Infrastructure choices that cost money
- **Question:** second region (Aurora Global) yes/no and budget; RDS Proxy yes/no; GPU instance size and hours; AWS Budgets limit; paging contact for `alert_sns_topic_arn`.
- **Answer:** ____ **Decided by / date:** ____
- **Unblocks:** I-1g, M-L4-3, DR-1.

## H-8 — Vector search engine (M-L4-1)
- **Question:** pgvector in Aurora (plan default) or OpenSearch? Postgres FTS or OpenSearch BM25?
- **Answer:** ____ **Decided by / date:** ____
- **Unblocks:** M-L4-1 design.

## H-9 — Cross-border PHI transfer to the LLM vendor (DPDP) (added 2026-11-27, research addition)
- **Question:** storage is in `ap-south-1`, but every turn sends the real user query (often PHI) to a US-based LLM vendor (Gemini/Anthropic/OpenAI). Is this transfer covered under DPDP (SCC-equivalent, vendor DPA, user consent wording)? Should PHI be minimized/tokenized in the prompt before it leaves the process?
- **Needs:** a lawyer who knows India's DPDP Act, cross-border transfer rules, and the chosen LLM vendor's DPA terms.
- **Answer:** ____ **Signed by / date:** ____
- **Unblocks:** S-14.

## H-10 — WhatsApp proactive messaging: template content and budget (added 2026-11-27, research addition)
- **Question:** reminders and outbox sends outside the 24-hour user-initiated window need Meta-approved message templates, not free-form text. Who writes and submits template content for approval, and what budget/volume is expected?
- **Needs:** a business/ops decision; template wording may also need H-6 (SaMD/CDSCO) review if it reads as a clinical claim.
- **Answer:** ____ **Decided by / date:** ____
- **Unblocks:** P23-S8.
