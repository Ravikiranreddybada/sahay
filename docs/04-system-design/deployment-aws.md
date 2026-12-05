# Deployment on AWS

## Topology
- **Region** ap-south-1, 3 AZs. VPC with public subnets (ALB, NAT) and private subnets (everything else).
- **ECS Fargate services**: `api` (min 6), `mcp-orders`, `mcp-care-services`, `mcp-claims`, `mcp-care-journeys` (min 2 each), `worker` (min 1).
- **Data**: Aurora PostgreSQL 16 (writer + reader, pgvector) behind a TLS-required RDS Proxy, ElastiCache Redis 7 (primary + replica), and encrypted S3 for versioned artifacts and audit logs. Trace buckets and trace queues are deliberately not deployed.
- **Edge**: CloudFront → WAF → ALB. Next.js static assets on CloudFront/S3; SSR on ECS or Vercel.
- **Secrets**: Secrets Manager (`ANTHROPIC_API_KEY`, DB creds). IAM task roles; Bedrock via IAM.
- IaC in [`infra/terraform`](../../infra/terraform).
- Set the Terraform `llm_provider` explicitly (default `anthropic`); production
  startup rejects automatic provider selection. Supply the corresponding provider key.

## CI/CD
This is the target release pipeline. The build plan does not wait for any of its gates
([ADR-0023](../05-decisions/ADR-0023-build-first-plan.md)).

```mermaid
flowchart LR
  PR[Pull request] --> T[pytest]
  T --> E[eval gate<br/>golden set vs baseline]
  E -->|pass| B[build images → ECR scan]
  B --> S[deploy staging]
  S --> SM[smoke + shadow eval on staging]
  SM --> C[canary 5 % prod, 30 min]
  C -->|SLOs + grounded rate OK| F[100 %]
  C -->|regression| R[auto-rollback]
```

## Prompt / model changes are deployments
- `prompt_version` is a config value; a change runs the full eval gate and goes through canary.
- Canary compares grounded rate, abstain rate, tool error rate and 👎 rate vs control; rollback on regression.
- KB changes (PR to `data/kb`) run retrieval evals; `kb_version` changes invalidate the semantic cache automatically.
