# Deferred — testing, evaluation, runtime proof, sign-off

**Nothing on this page blocks a build phase.** It is the record of what is not yet known.
Do it before real users depend on Sahay: this is a healthcare assistant, and none of the clinical,
legal or runtime items below has been approved.

## Testing and evaluation
| ID | Later work |
|---|---|
| all `BUILT` items from phases A-D | Write tests; run `pytest -q` and `python -m evals.run_evals` (in `backend/`) |
| M-6, M-10, M-11 | Grow the eval set; clinician review of emergency and medicine cases (files exist, marked `needs_review`) |
| M-L4-0 | Run the model bake-off and fill `bakeoff-results.md` |
| M-8 | Configure and calibrate the judge |
| SDE-7 | Retrieval benchmark: recall@5 and MRR on a labelled set |
| SDE-1, SDE-11 | Load tests for the API and the rate limiter |
| SDE-3, DR-2 | Chaos tests and a game day |
| FE-3, FE-4, FE-5 | Review browser evidence; screen-reader and visual checks (ask before browser automation) |

## Runtime checks (steps in [runtime-checks.md](runtime-checks.md))
| ID | Check |
|---|---|
| RC-1 | Terraform plan and staging apply (covers P0-B, R-12, R-13, I-1a to I-1g, S-12, I-4, I-5, SDE-4) |
| RC-2 | Checkpoint redaction against Postgres |
| RC-3 | MCP production start refuses to run without a database |
| RC-4 | Model IDs valid for your key (M-7) |
| RC-5 | WAF body size and CSP in a real browser (I-6) |
| RC-6 | First real image pipeline run (P0-F, SDE-5) |
| RC-7 | IdP logout and token revocation (S-5) |
| RC-8 | Paging reaches a person (I-3, R-11, R-14) |
| RC-9 | Load test at twice expected peak |
| RC-10 | GPU lane failover (M-L4-3) |

## Decisions and sign-off
Engineering uses the defaults in [external-signoff.md](external-signoff.md). Status there: pending.

| ID | Topic |
|---|---|
| H-1 | Family consent flow |
| H-2 | Clinical data source and clinician sign-off |
| H-3 | Retention periods |
| H-4 | Cold trace path |
| H-5 | WhatsApp number ownership |
| H-6 | Medical-device and CDSCO wording |
| H-7 | Paid infrastructure and paging contact |
| H-8 | Vector search engine |
| H-9 | Cross-border health data transfer to the model vendor |
| H-10 | WhatsApp message templates and budget |

## Other evidence
| ID | Item |
|---|---|
| M-13 | Licensed Indian drug brand-to-molecule dataset |
| SDE-9 | Real users or pilot numbers |
