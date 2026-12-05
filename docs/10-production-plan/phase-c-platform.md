# Phase C — Platform: Terraform, CI/CD, runbooks

Rules: [agent-protocol.md](agent-protocol.md). Status: [tracker.md](tracker.md).
Writing the code finishes the item. `terraform fmt` and `validate` are cheap and worth running (terraform is installed here).
Applying to AWS is [deferred](deferred.md) and needs your explicit go-ahead because it costs money.
Paid resources stay behind variables that default to off.

## C1 — Terraform gaps (`infra/terraform/`) — built 2026-11-29
| ID | Build |
|---|---|
| I-1e | Finish encryption with the customer-managed key and add database secret rotation. |
| I-1f | Add what is missing of CloudTrail, GuardDuty, Security Hub, Config, WAF logging, ALB access logs, VPC flow logs. |
| I-1g | RDS Proxy, second-region decision (variable, off), SNS paging topic with a subscription variable, dashboards, AWS Budgets, alarms with `alarm_actions`. |
| S-12 | TLS between the hub and the MCP services (Service Connect or mTLS) and per-service token rotation. Also `backend/sahay/mcp_servers/hub.py`, `config.py`. |
| D-11 | Remove the unused S3 trace bucket and trace SQS queues and their IAM grants (default for H-4). Keep or add only the queue SDE-10 uses. Update `infra/terraform/README.md` and `docs/04-system-design/deployment-aws.md`. |

## C2 — Delivery — built 2026-11-29
| ID | Build |
|---|---|
| P0-F | New `.github/workflows/build-push.yml`: build once, tag by git SHA, Trivy scan, cosign sign, push to ECR, update ECS, compare `/v1/meta` SHA. AWS via OIDC, least-privilege `permissions:`, actions pinned by commit SHA. Fix the release workflow so the `/v1/meta` output is used. |
| SDE-5 | `.github/workflows/cd.yml`: build -> staging -> smoke step -> promote, with a rollback step. Make the eval gate an optional input that defaults to off. |
| SDE-4 | `staging.tfvars.example` and an apply guide in `infra/terraform/README.md`, so one `terraform apply` is all that is left. |

The existing `.github/workflows/ci.yml` still runs tests and the eval gate on push. It reports; it does not block a phase here.
If a red CI check blocks a merge, change the branch protection or the workflow yourself.

## C3 — Runbooks and data performance — built 2026-11-29
| ID | Build |
|---|---|
| DR-1 | `docs/10-production-plan/dr-runbook.md`: restore-from-snapshot and database failover steps, empty evidence table. |
| DR-3 | Extend that runbook with the app-tier choice (default: accept single-region downtime) and the steps. |
| SDE-6 | PgBouncer config (compose service and Terraform variable), partition and retention notes, and an `EXPLAIN` script to run later. New indexes only if D-5 and D-9 missed any. |
