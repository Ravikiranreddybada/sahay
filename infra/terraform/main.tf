# Sahay on AWS (ap-south-1). Topology and sizing: docs/04-system-design/deployment-aws.md
terraform {
  backend "s3" {}
  required_version = ">= 1.6"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.60" }
  }
}

provider "aws" { region = var.region }


module "vpc" {
  source                 = "terraform-aws-modules/vpc/aws"
  version                = "~> 5.13"
  name                   = "sahay-${var.environment}"
  cidr                   = "10.20.0.0/16"
  azs                    = ["${var.region}a", "${var.region}b", "${var.region}c"]
  public_subnets         = ["10.20.0.0/22", "10.20.4.0/22", "10.20.8.0/22"]
  private_subnets        = ["10.20.32.0/20", "10.20.48.0/20", "10.20.64.0/20"]
  enable_nat_gateway     = true
  one_nat_gateway_per_az = true
}

resource "aws_ecs_cluster" "this" {
  name = "sahay-${var.environment}"
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_secretsmanager_secret" "anthropic" { name = "sahay-${var.environment}/anthropic-api-key" }

# Values are set out of band (`aws secretsmanager put-secret-value`), never in Terraform state.
# The API refuses to start in prod without a strong auth secret (sahay/main.py check_settings).
resource "aws_secretsmanager_secret" "auth" { name = "sahay-${var.environment}/auth-secret" } # signs session tokens (>= 32 chars)
resource "aws_secretsmanager_secret" "mcp_token" {
  for_each = toset(var.mcp_servers)
  name     = "sahay-${var.environment}/mcp/${each.key}-token"
}
resource "aws_secretsmanager_secret" "database_url" { name = "sahay-${var.environment}/database-url" } # postgresql://… built from the RDS managed secret
resource "aws_secretsmanager_secret" "whatsapp_access_token" { name = "sahay-${var.environment}/whatsapp-access-token" }
resource "aws_secretsmanager_secret" "whatsapp_app_secret" { name = "sahay-${var.environment}/whatsapp-app-secret" }
resource "aws_secretsmanager_secret" "whatsapp_verify_token" { name = "sahay-${var.environment}/whatsapp-verify-token" }
resource "aws_secretsmanager_secret" "whatsapp_phone_number_id" { name = "sahay-${var.environment}/whatsapp-phone-number-id" }
resource "aws_secretsmanager_secret" "outbox_encryption_key" { name = "sahay-${var.environment}/outbox-encryption-key" }

# Fargate needs an execution role to pull images, write logs and read the secrets above.
resource "aws_iam_role" "ecs_exec" {
  name = "sahay-${var.environment}-ecs-exec"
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
  name = "sahay-${var.environment}-ecs-worker-exec"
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
        aws_secretsmanager_secret.whatsapp_access_token.arn,
        aws_secretsmanager_secret.whatsapp_phone_number_id.arn,
        aws_secretsmanager_secret.outbox_encryption_key.arn,
      ]
    }]
  })
}

# Application permissions are deliberately separate from the execution role.
# The latter only pulls images/writes logs/loads task-definition secrets;
# application code receives the narrow data-plane permissions it needs.
resource "aws_iam_role" "ecs_task" {
  name = "sahay-${var.environment}-ecs-task"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

# The current worker polls the shared Postgres outbox; it does not consume SQS
# and therefore receives no SQS/S3 application permissions.
resource "aws_iam_role" "ecs_worker_task" {
  name = "sahay-${var.environment}-ecs-worker-task"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role" "mcp_exec" {
  for_each = toset(var.mcp_servers)
  name     = "sahay-${var.environment}-mcp-${each.key}-exec"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "mcp_exec" {
  for_each   = toset(var.mcp_servers)
  role       = aws_iam_role.mcp_exec[each.key].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "mcp_exec_secret" {
  for_each = toset(var.mcp_servers)
  name     = "read-mcp-${each.key}-secrets"
  role     = aws_iam_role.mcp_exec[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = [aws_secretsmanager_secret.mcp_token[each.key].arn, aws_secretsmanager_secret.database_url.arn]
    }]
  })
}

resource "aws_iam_role" "mcp_task" {
  for_each = toset(var.mcp_servers)
  name     = "sahay-${var.environment}-mcp-${each.key}-task"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "ecs_task_data_plane" {
  name = "sahay-${var.environment}-data-plane"
  role = aws_iam_role.ecs_task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["kms:GenerateDataKey", "kms:Decrypt"]
        Resource = [aws_kms_key.data.arn]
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
        aws_secretsmanager_secret.database_url,
        aws_secretsmanager_secret.whatsapp_access_token,
        aws_secretsmanager_secret.whatsapp_app_secret,
        aws_secretsmanager_secret.whatsapp_verify_token,
        aws_secretsmanager_secret.whatsapp_phone_number_id,
        aws_secretsmanager_secret.outbox_encryption_key,
      ] : s.arn]
    }]
  })
}

resource "aws_cloudwatch_log_group" "app" {
  name              = "/sahay/${var.environment}/app"
  retention_in_days = 30 # traces in logs are PII-redacted (INC-014); keep retention short anyway
}
