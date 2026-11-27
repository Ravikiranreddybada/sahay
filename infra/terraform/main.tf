# Sahay on AWS (ap-south-1). Topology and sizing: docs/04-system-design/deployment-aws.md
terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.60" }
  }
}

provider "aws" { region = var.region }

module "vpc" {
  source                 = "terraform-aws-modules/vpc/aws"
  version                = "~> 5.13"
  name                   = "sahay"
  cidr                   = "10.20.0.0/16"
  azs                    = ["${var.region}a", "${var.region}b", "${var.region}c"]
  public_subnets         = ["10.20.0.0/22", "10.20.4.0/22", "10.20.8.0/22"]
  private_subnets        = ["10.20.32.0/20", "10.20.48.0/20", "10.20.64.0/20"]
  enable_nat_gateway     = true
  one_nat_gateway_per_az = true
}

resource "aws_ecs_cluster" "this" {
  name = "sahay"
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_secretsmanager_secret" "anthropic" { name = "sahay/anthropic-api-key" }

# Values are set out of band (`aws secretsmanager put-secret-value`), never in Terraform state.
# The API refuses to start in prod without a strong auth secret (sahay/main.py check_settings).
resource "aws_secretsmanager_secret" "auth" { name = "sahay/auth-secret" }          # signs session tokens (>= 32 chars)
resource "aws_secretsmanager_secret" "mcp_token" { name = "sahay/mcp-token" }       # hub -> MCP service auth (INC-011)
resource "aws_secretsmanager_secret" "database_url" { name = "sahay/database-url" } # postgresql://… built from the RDS managed secret
resource "aws_secretsmanager_secret" "whatsapp_access_token" { name = "sahay/whatsapp-access-token" }
resource "aws_secretsmanager_secret" "whatsapp_app_secret" { name = "sahay/whatsapp-app-secret" }
resource "aws_secretsmanager_secret" "whatsapp_verify_token" { name = "sahay/whatsapp-verify-token" }
resource "aws_secretsmanager_secret" "whatsapp_phone_number_id" { name = "sahay/whatsapp-phone-number-id" }

# Fargate needs an execution role to pull images, write logs and read the secrets above.
resource "aws_iam_role" "ecs_exec" {
  name = "sahay-ecs-exec"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "ecs_exec" {
  role       = aws_iam_role.ecs_exec.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# Worker and migration tasks do not need the API's provider or webhook-verification
# secrets. Their execution role can fetch only the values injected below.
resource "aws_iam_role" "ecs_worker_exec" {
  name = "sahay-ecs-worker-exec"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "ecs_worker_exec" {
  role       = aws_iam_role.ecs_worker_exec.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "ecs_worker_exec_secrets" {
  name = "read-sahay-worker-secrets"
  role = aws_iam_role.ecs_worker_exec.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["secretsmanager:GetSecretValue"]
      Resource = [
        aws_secretsmanager_secret.database_url.arn,
        aws_secretsmanager_secret.auth.arn,
        aws_secretsmanager_secret.mcp_token.arn,
        aws_secretsmanager_secret.whatsapp_access_token.arn,
        aws_secretsmanager_secret.whatsapp_phone_number_id.arn,
      ]
    }]
  })
}

# Application permissions are deliberately separate from the execution role.
# The latter only pulls images/writes logs/loads task-definition secrets;
# application code receives the narrow data-plane permissions it needs.
resource "aws_iam_role" "ecs_task" {
  name = "sahay-ecs-task"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

# The current worker polls the shared Postgres outbox; it does not consume SQS
# and therefore receives no SQS/S3 application permissions.
resource "aws_iam_role" "ecs_worker_task" {
  name = "sahay-ecs-worker-task"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "ecs_task_data_plane" {
  name = "sahay-data-plane"
  role = aws_iam_role.ecs_task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["sqs:SendMessage", "sqs:GetQueueAttributes"]
        Resource = [for queue in aws_sqs_queue.jobs : queue.arn]
      },
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject"]
        Resource = ["${aws_s3_bucket.traces.arn}/*"]
      },
    ]
  })
}

resource "aws_iam_role_policy" "ecs_exec_secrets" {
  name = "read-sahay-secrets"
  role = aws_iam_role.ecs_exec.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["secretsmanager:GetSecretValue"]
      Resource = [for s in [
        aws_secretsmanager_secret.anthropic,
        aws_secretsmanager_secret.auth,
        aws_secretsmanager_secret.mcp_token,
        aws_secretsmanager_secret.database_url,
        aws_secretsmanager_secret.whatsapp_access_token,
        aws_secretsmanager_secret.whatsapp_app_secret,
        aws_secretsmanager_secret.whatsapp_verify_token,
        aws_secretsmanager_secret.whatsapp_phone_number_id,
      ] : s.arn]
    }]
  })
}

resource "aws_cloudwatch_log_group" "app" {
  name              = "/sahay/app"
  retention_in_days = 30 # traces in logs are PII-redacted (INC-014); keep retention short anyway
}
