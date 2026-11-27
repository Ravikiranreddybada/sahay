output "public_alb_dns_name" {
  description = "Public API load-balancer DNS name. Prefer the Route 53 alias when configured."
  value       = aws_lb.public.dns_name
}

output "outbox_migration_task_definition_arn" {
  description = "Run this one-shot ECS task and wait for exit 0 before deploying API/worker releases."
  value       = aws_ecs_task_definition.outbox_migrate.arn
}

output "ecs_cluster_name" {
  description = "ECS cluster containing the one-shot migration task."
  value       = aws_ecs_cluster.this.name
}

output "private_subnet_ids" {
  description = "Private subnets for one-shot task networking."
  value       = module.vpc.private_subnets
}

output "app_security_group_id" {
  description = "Security group for API, workers, MCP, and one-shot migration tasks."
  value       = aws_security_group.app.id
}
