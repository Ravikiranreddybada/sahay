# Aurora PostgreSQL 16 (checkpoints, tickets, feedback, pgvector) + ElastiCache Redis 7 (rate limit, semantic cache, locks)
resource "aws_db_subnet_group" "db" {
  name       = "sahay-${var.environment}-db"
  subnet_ids = module.vpc.private_subnets
}

resource "aws_rds_cluster" "pg" {
  cluster_identifier = "sahay-${var.environment}-pg"
  engine             = "aurora-postgresql"
  engine_version     = "16.4"
  # Aurora PostgreSQL 16 supports pgvector; migration 016 enables the extension.
  database_name                   = "sahay_${replace(var.environment, "-", "_")}"
  master_username                 = "sahay_${replace(var.environment, "-", "_")}"
  manage_master_user_password     = true
  db_subnet_group_name            = aws_db_subnet_group.db.name
  vpc_security_group_ids          = [aws_security_group.data.id]
  storage_encrypted               = true
  kms_key_id                      = aws_kms_key.data.arn
  backup_retention_period         = 7
  deletion_protection             = true
  enabled_cloudwatch_logs_exports = ["postgresql"]
}

resource "aws_rds_cluster_instance" "pg" {
  count                                 = 2 # writer + reader (pgvector reads, analytics)
  identifier                            = "sahay-${var.environment}-pg-${count.index}"
  cluster_identifier                    = aws_rds_cluster.pg.id
  instance_class                        = "db.r7g.large"
  engine                                = aws_rds_cluster.pg.engine
  performance_insights_enabled          = true
  performance_insights_retention_period = 7
}

resource "aws_iam_role" "rds_proxy" {
  name               = "sahay-${var.environment}-rds-proxy"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Principal = { Service = "rds.amazonaws.com" }, Action = "sts:AssumeRole" }] })
}

resource "aws_iam_role_policy" "rds_proxy_secret" {
  name   = "read-rds-managed-secret"
  role   = aws_iam_role.rds_proxy.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = [aws_rds_cluster.pg.master_user_secret[0].secret_arn] }] })
}

resource "aws_db_proxy" "pg" {
  name                   = "sahay-${var.environment}-pg"
  engine_family          = "POSTGRESQL"
  require_tls            = true
  role_arn               = aws_iam_role.rds_proxy.arn
  vpc_subnet_ids         = module.vpc.private_subnets
  vpc_security_group_ids = [aws_security_group.data.id]
  auth {
    auth_scheme = "SECRETS"
    secret_arn  = aws_rds_cluster.pg.master_user_secret[0].secret_arn
    iam_auth    = "DISABLED"
  }
}

resource "aws_db_proxy_default_target_group" "pg" {
  db_proxy_name = aws_db_proxy.pg.name
  connection_pool_config {
    max_connections_percent      = 80
    max_idle_connections_percent = 50
    connection_borrow_timeout    = 30
  }
}

resource "aws_db_proxy_target" "pg" {
  db_proxy_name         = aws_db_proxy.pg.name
  target_group_name     = aws_db_proxy_default_target_group.pg.name
  db_cluster_identifier = aws_rds_cluster.pg.id
}

resource "aws_elasticache_subnet_group" "redis" {
  name       = "sahay-${var.environment}-redis"
  subnet_ids = module.vpc.private_subnets
}

resource "aws_elasticache_parameter_group" "redis" {
  name   = "sahay-${var.environment}-redis"
  family = "redis7"
  parameter {
    name  = "maxmemory-policy"
    value = "volatile-lru"
  }
}

resource "aws_elasticache_replication_group" "redis" {
  replication_group_id       = "sahay-${var.environment}-redis"
  description                = "rate limits, semantic cache, thread locks"
  engine                     = "redis"
  engine_version             = "7.1"
  node_type                  = "cache.r7g.large"
  num_cache_clusters         = 2
  automatic_failover_enabled = true
  multi_az_enabled           = true
  at_rest_encryption_enabled = true
  kms_key_id                 = aws_kms_key.data.arn
  transit_encryption_enabled = true
  subnet_group_name          = aws_elasticache_subnet_group.redis.name
  parameter_group_name       = aws_elasticache_parameter_group.redis.name
  security_group_ids         = [aws_security_group.data.id]
  snapshot_retention_limit   = 7
}

# Versioned, encrypted artifacts are used for reproducible KB/index releases.
resource "aws_s3_bucket" "artifacts" {
  bucket        = "sahay-${var.environment}-${data.aws_caller_identity.current.account_id}-artifacts"
  force_destroy = false
}

resource "aws_s3_bucket_versioning" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  versioning_configuration { status = "Enabled" }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.data.arn
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "artifacts" {
  bucket                  = aws_s3_bucket.artifacts.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_policy" "artifacts_tls_only" {
  bucket = aws_s3_bucket.artifacts.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.artifacts.arn, "${aws_s3_bucket.artifacts.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}
