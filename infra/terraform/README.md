# Terraform (AWS, ap-south-1)

Production topology in `docs/04-system-design/deployment-aws.md`: VPC (3 AZ), ECS Fargate
(api + 5 MCP services), public + internal ALB, Aurora PostgreSQL 16 with an
RDS Proxy, ElastiCache Redis 7, encrypted artifact/audit buckets, Secrets
Manager, target-tracking autoscaling on CPU utilization.

The public ALB terminates TLS, redirects HTTP to HTTPS, has an ECS IP target
group checked via `/readyz`, and is protected with AWS managed WAF rules. The
internal ALB routes by `X-Sahay-Service` to its respective MCP target group.
Supplying `internal_acm_certificate_arn` enables TLS from hub tasks to that
ALB. Each MCP service has a distinct secret; the optional approved rotation
Lambda rotates it every 30 days with a previous-token rollout overlap.
The ECS deployment circuit breaker rolls back failed rolling deployments.
The `sahay-whatsapp-worker` ECS service runs the backend's
`python -m sahay.channels.run_worker` entrypoint independently of API tasks.
It relies on the backend's shared Postgres inbound/outbox adapters, so run the explicit
`python -m sahay.channels.migrate_outbox` migration against the production DB
before deploying it. No unused trace S3 bucket or trace SQS queue is
provisioned; the worker polls the Postgres outbox. The same
process also runs reminders, retention and erasure retries (see
`docs/04-system-design/reliability-and-degradation.md`). The API tasks get
`SAHAY_TRUSTED_PROXY_CIDRS` set to the public subnets so the client address can be
read from the load balancer's `X-Forwarded-For`. Known gap: the worker task
definition sets no LLM provider or API key, so it would answer with the offline engine.

Before applying, create and validate an ACM certificate in `ap-south-1`, put
secret values in Secrets Manager, and use immutable ECR image digests. DNS is
optional, but the hostname and Route 53 zone must be supplied together.
Populate the four `sahay/whatsapp-*` secrets before enabling WhatsApp delivery.

## State and environments

Apply `bootstrap/` separately with `region`, a globally unique `state_bucket_name`,
and `lock_table_name`. Keep its local state securely: it owns the encrypted,
versioned backend bucket and DynamoDB lock table. Both reject accidental destruction.
Initialize each environment with its own state key, for example:

```bash
terraform init -backend-config="bucket=<state-bucket>" \
  -backend-config="key=staging/terraform.tfstate" \
  -backend-config="region=ap-south-1" -backend-config="dynamodb_table=<lock-table>"
```

Set `environment` separately for every deployment. Existing installations need
a reviewed migration plan: adding environment prefixes changes resource names,
and some resources (including databases) may be replaced. Never apply this naming
change blindly to a stack containing data. API and MCP ECR repositories use
immutable image tags, scan on push, and retain the latest 100 images.

```bash
terraform init && terraform validate
terraform plan \
  -var environment=staging \
  -var api_image=<ecr>/sahay-api@sha256:<digest> \
  -var mcp_image=<ecr>/sahay-api@sha256:<digest> \
  -var public_acm_certificate_arn=<acm-certificate-arn> \
  -var oidc_issuer=https://id.example.com/ \
  -var oidc_audience=sahay-api \
  -var web_origin=https://app.example.com
```

To manage the public DNS alias as well, also pass
`-var public_domain_name=api.example.com -var route53_zone_id=Z...`.

## Staging apply

Copy `staging.tfvars.example`, replace its placeholders with environment values,
then run the following single apply:

```bash
terraform init -backend-config="bucket=<state-bucket>" -backend-config="key=staging/terraform.tfstate" -backend-config="region=ap-south-1" -backend-config="dynamodb_table=<lock-table>"
terraform apply -var-file=staging.tfvars
```

This creates paid AWS resources and remains an explicit operator action.

## Data-layer operations

The `pgbouncer` Compose profile provides a local transaction pooler; production
uses the TLS-required RDS Proxy. Set `pgbouncer_enabled=true` only after the
database secret points to that proxy endpoint. Retention is app-controlled and
disabled unless its feature flag is enabled. Before partitioning retained tables
by month or changing retention, use the approved migration and policy. Run
`explain-data-path.sql` manually against a production-like copy and record only
non-sensitive planner evidence.

## Release order

1. Apply infrastructure and populate every referenced Secrets Manager value.
2. Run the one-shot migration task with the output task definition in the same
   private subnets and security group as the services. Wait for it to stop and
   require `exitCode: 0` in the ECS task description before changing the API or
   worker image.
3. Deploy the immutable image digest to staging; run the protected
   `release-verification` workflow with the staging URL and release commit SHA.
4. Promote only after its real-model eval and `/healthz` + `/readyz` smoke gate
   succeed and the production environment approval is granted.

The migration task is intentionally invoked by the protected release runner,
not Terraform: this prevents database DDL from running merely because someone
plans or applies infrastructure. The relevant Terraform outputs are
`outbox_migration_task_definition_arn`, `ecs_cluster_name`,
`private_subnet_ids`, and `app_security_group_id`.
