# Human Decisions — clinical, legal, licence, business

**Deferred since 2026-11-29: nothing here blocks any build phase** ([deferred.md](deferred.md)).
Build with the answers below as defaults. The "Unblocks" lines show which code a decision shapes.

These decisions no longer block engineering. Conservative implementation defaults
are recorded in `external-signoff.md`; all clinical, legal, regulatory, licence,
paid-infrastructure, and runtime review is represented by that one consolidated
external gate. Linked code may finish while the product remains unapproved for a
public healthcare launch.

## H-1 — Consent for family health records (S-4)
- **Question:** how does a non-self family member give, see, and revoke consent? OTP to their own phone? In-app? Paper?
- **Needs:** a lawyer who knows India's DPDP Act (consent manager rules, children and guardians).
- **Answer:** OTP to the member's verified phone with revocation and receipt. **External signoff:** PENDING
- **Unblocks:** S-4.

## H-2 — Clinical data source and sign-off (P0-E, M-6, M-9)
- **Question:** which drug-interaction source (RxNorm/RxNav, openFDA, DrugBank licence, an Indian brand-to-molecule source)? Who signs off the curated tables, lab reference ranges (age/sex/pregnancy), and the emergency phrase list in each language?
- **Needs:** licence cost and terms read by a person; a named clinician.
- **Answer:** Integrate authoritative public sources with provenance; fail closed outside known coverage. **External signoff:** PENDING
- **Unblocks:** data part of P0-E; clinical cases in M-6; accuracy part of M-9.

## H-3 — Retention periods and DPDP purpose limitation (D-7, W-1)
- **Question:** how many days to keep traces, feedback, handoff packets, outbox, inbound dedup, idempotency, reminder logs? Any legal minimum (for example records that must be kept)? Erasure exceptions?
- **Needs:** legal input.
- **Answer (engineering defaults; job off by default):** traces 30, feedback 90, handoffs 30, outbox 30, inbound_seen 7, idempotency 7, reminder_log 90, access_audit 365.
- **External signoff:** PENDING
- **Unblocks:** D-7 defaults, S-2 exceptions, W-1.

## H-4 — Cold trace path: build it or delete it (D-11)
- **Question:** keep the S3 parquet trace archive and SQS queues (then build the writer) or remove those Terraform resources?
- **Answer:** REMOVE until an operated archive is funded. **External signoff:** PENDING
- **Unblocks:** D-11.

## H-5 — WhatsApp number ownership policy (P23-S3)
- **Question:** how do we prove a phone number belongs to the account (OTP at link time? re-verify every N days? extra confirm for write actions)?
- **Answer:** OTP at link time; reverify before sensitive writes. **External signoff:** PENDING
- **Unblocks:** P23-S3.

## H-6 — Medical-device software (SaMD) and CDSCO wording (P23-S7)
- **Question:** is the product a medical device under Indian rules? What words may the product use ("assistant", "information", never "diagnose")?
- **Needs:** regulatory advice.
- **Answer:** Informational assistant wording; no diagnosis or treatment claims. **External signoff:** PENDING
- **Unblocks:** copy changes listed in `regulatory-claims.md`.

## H-7 — Infrastructure choices that cost money
- **Question:** second region (Aurora Global) yes/no and budget; RDS Proxy yes/no; GPU instance size and hours; AWS Budgets limit; paging contact for `alert_sns_topic_arn`.
- **Answer:** Paid resources optional/off by default; configure budgets and contacts at deployment. **External signoff:** PENDING
- **Unblocks:** I-1g, M-L4-3, DR-1.

## H-8 — Vector search engine (M-L4-1)
- **Question:** pgvector in Aurora (plan default) or OpenSearch? Postgres FTS or OpenSearch BM25?
- **Answer:** pgvector plus PostgreSQL full-text search. **External signoff:** PENDING
- **Unblocks:** M-L4-1 design.

## H-9 — Cross-border PHI transfer to the LLM vendor (DPDP) (added 2026-11-27, research addition)
- **Question:** storage is in `ap-south-1`, but every turn sends the real user query (often PHI) to a US-based LLM vendor (Gemini/Anthropic/OpenAI). Is this transfer covered under DPDP (SCC-equivalent, vendor DPA, user consent wording)? Should PHI be minimized/tokenized in the prompt before it leaves the process?
- **Needs:** a lawyer who knows India's DPDP Act, cross-border transfer rules, and the chosen LLM vendor's DPA terms.
- **Answer:** Minimize/tokenize direct identifiers before every remote model call. **External signoff:** PENDING
- **Unblocks:** S-14.

## H-10 — WhatsApp proactive messaging: template content and budget (added 2026-11-27, research addition)
- **Question:** reminders and outbox sends outside the 24-hour user-initiated window need Meta-approved message templates, not free-form text. Who writes and submits template content for approval, and what budget/volume is expected?
- **Needs:** a business/ops decision; template wording may also need H-6 (SaMD/CDSCO) review if it reads as a clinical claim.
- **Answer:** Approved templates required; proactive messaging disabled until template IDs and budget are configured. **External signoff:** PENDING
- **Unblocks:** P23-S8.
