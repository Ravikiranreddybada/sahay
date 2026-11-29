# Runtime Checks — things an agent cannot prove

**Deferred since 2026-11-29: nothing here blocks any build phase** ([deferred.md](deferred.md)).
Work-order IDs below refer to the full specs in [archive/](archive/).

These need AWS, a browser, a real key, or a real run. An agent may prepare commands. An agent may **not** say they passed
without running them. When you run one, paste the evidence into [tracker.md](tracker.md).
Rule from the user: **ask before using Playwright / Chrome.**

Each check lists: what it proves, the exact steps, the pass condition, and the evidence to paste.

---

## RC-1 — Terraform plan and staging apply (audit section 9 item 1)
- **Proves:** the stack can serve traffic. Closes P0-B1, P0-B2, P0-B3, R-12, I-1, S-12, I-4, I-5.
- **Needs:** AWS account, `terraform` installed (it is NOT installed on the dev Mac today: `brew install terraform`), a staging workspace.
- **Steps:**
  1. `cd infra/terraform && terraform init && terraform fmt -check && terraform validate`
  2. `terraform plan -var-file=staging.tfvars -out=plan.out` and read it. Save `terraform show plan.out | head -200`.
  3. `terraform apply plan.out` (staging only).
  4. From the API task: `curl -s localhost:8000/readyz` -> HTTP 200; `curl -s -H "authorization: Bearer <ops token>" <api>/v1/meta` -> tool count equals the number of MCP servers deployed; `hub.tools` is not empty.
  5. Kill one MCP task; confirm the API stays ready and recovers.
  6. Write on one API task and read on another: data is consistent (shared Postgres, not container SQLite).
  7. Run `terraform plan` again: it must show **no changes** (and `desired_count` must not reset after you scale).
- **Pass:** all seven true. **Evidence:** pasted outputs of 1, 2 (summary counts), 4, 6, 7.

## RC-2 — Checkpoint redaction (audit section 9 item 2)
- **Proves:** S-1. This one is LOCAL: the work order S-1 has the test. If S-1 reports `NOT-REPRODUCED`, a human repeats it once against Postgres checkpoints (`SAHAY_DATABASE_URL`): send an Aadhaar-shaped string, then `SELECT * FROM checkpoint_writes` and search for the digits.
- **Pass:** raw digits absent. **Evidence:** the query and its empty result.

## RC-3 — MCP database default (audit section 9 item 3)
- **Proves:** P0-B2. The `domain_db` property in `config.py` falls back to a file path when no URL is set; `check_settings` must refuse that for MCP tasks in prod.
- **Steps:** `SAHAY_ENV=prod ... python -m sahay.mcp_servers.servers orders --http 8101` with no `SAHAY_DATABASE_URL` -> must exit non-zero with a clear message.
- **Pass:** non-zero exit. **Evidence:** the command and its output. (The LOCAL test `test_p0b_mcp_prod_requires_database_url` covers the same; this is the human double-check on the real entrypoint.)

## RC-4 — Gemini model ID exists for your key (audit section 9 item 4, M-7)
- **Steps:** with your own key in your shell (do not paste it anywhere): list models from the provider's API and check that the configured IDs appear. Then send one short request per tier.
- **Pass:** both tier IDs listed and return 200. **Evidence:** model IDs only (never the key).

## RC-5 — WAF body-size rule and CSP against the real web app (audit section 9 item 5, I-6)
- **Needs:** staging with WAF; a browser. **Ask the user before using Playwright/Chrome.**
- **Steps:** (a) POST a chat body and a history body at 4 KB, 8 KB, 9 KB, 50 KB through the WAF: note which are blocked by `SizeRestrictions_BODY`. (b) Load the web app with the production CSP, open the console: no CSP violations, hydration completes, chat works.
- **Pass:** legitimate payloads pass; no CSP errors. **Evidence:** a table of sizes and status codes; the console log (empty of CSP errors).

## RC-6 — First real image pipeline run (P0-F)
- **Steps:** push a branch; run the build workflow; confirm Trivy scans, cosign signs, ECR has the SHA tag, ECS rolls forward, `/v1/meta` SHA equals the commit, approval gate waits for a reviewer, rollback works by redeploying the previous SHA.
- **Pass:** all true. **Evidence:** workflow run URL + `/v1/meta` output.

## RC-7 — IdP logout and token revocation (S-5)
- **Steps:** log in with the real IdP; log out; confirm the IdP session ended (`end_session`) and the old access token gets 401 from the API.
- **Pass:** 401 after logout. **Evidence:** the two requests/responses (tokens redacted).

## RC-8 — Paging works (I-3, R-11)
- **Steps:** trigger a test alarm (set a threshold to fire); confirm the SNS subscriber (phone/pager) receives it and the message links the runbook.
- **Pass:** page received within 2 minutes. **Evidence:** screenshot or message text.

## RC-9 — Load test at 2x expected peak (phase 2 exit)
- **Steps:** use `backend/loadtest/` (read `docs/04-system-design/load-testing.md`). Staging, offline engine first, then a real model with a small cost cap. Record p50/p95, error rate, autoscale events, rate-limiter and admission behavior, DB connections.
- **Pass:** meets the SLOs in `docs/04-system-design/observability-and-slos.md`. **Evidence:** the report file path and the summary table.

## RC-10 — L4 GPU lane (M-L4-3)
- **Steps:** apply `gpu.tf` in staging; run the bake-off script (M-L4-0); confirm the real-inference health check fails when the model server is stopped, and the router falls through to the hosted lane.
- **Pass:** failover works; bake-off numbers filled. **Evidence:** pasted tables.

## Add a new check
Copy a block. Give it the next RC number. Add it to the tracker.
