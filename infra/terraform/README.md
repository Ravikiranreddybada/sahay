# Terraform (AWS, ap-south-1)

Production topology in `docs/04-system-design/deployment-aws.md`: VPC (3 AZ), ECS Fargate
(api + 4 MCP services), public + internal ALB, Aurora PostgreSQL 16, ElastiCache Redis 7, SQS (+DLQ), S3 trace lake,
Secrets Manager, target-tracking autoscaling on in-flight turns.

The public ALB terminates TLS, redirects HTTP to HTTPS, has an ECS IP target
group checked via `/readyz`, and is protected with AWS managed WAF rules. The
internal ALB routes `/<mcp-server>/...` to its respective MCP task target group.
The ECS deployment circuit breaker rolls back failed rolling deployments.
The `sahay-whatsapp-worker` ECS service runs the backend's
`python -m sahay.channels.run_worker` entrypoint independently of API tasks.
It relies on the backend's shared Postgres inbound/outbox adapters, so run the explicit
`python -m sahay.channels.migrate_outbox` migration against the production DB
before deploying it. SQS queues are provisioned for future ingestion and jobs,
but this current worker polls the Postgres outbox rather than SQS.

Before applying, create and validate an ACM certificate in `ap-south-1`, put
secret values in Secrets Manager, and use immutable ECR image digests. DNS is
optional, but the hostname and Route 53 zone must be supplied together.
Populate the four `sahay/whatsapp-*` secrets before enabling WhatsApp delivery.

```bash
terraform init && terraform validate
terraform plan \
  -var api_image=<ecr>/sahay-api@sha256:<digest> \
  -var mcp_image=<ecr>/sahay-api@sha256:<digest> \
  -var public_acm_certificate_arn=<acm-certificate-arn> \
  -var oidc_issuer=https://id.example.com/ \
  -var oidc_audience=sahay-api \
  -var web_origin=https://app.example.com
```

To manage the public DNS alias as well, also pass
`-var public_domain_name=api.example.com -var route53_zone_id=Z...`.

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
