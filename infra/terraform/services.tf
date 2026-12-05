# ECS Fargate services: api (public ALB), one service per MCP server (internal ALB).
resource "aws_security_group" "alb" {
  name   = "sahay-${var.environment}-alb"
  vpc_id = module.vpc.vpc_id
  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "app" {
  name   = "sahay-${var.environment}-app"
  vpc_id = module.vpc.vpc_id
  ingress {
    from_port       = 8000
    to_port         = 8200
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
    self            = true
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "internal_alb" {
  name   = "sahay-${var.environment}-internal-alb"
  vpc_id = module.vpc.vpc_id
  ingress {
    from_port       = 80
    to_port         = 80
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }
  egress {
    from_port       = 8101
    to_port         = 8101
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }
}

resource "aws_security_group_rule" "mcp_from_internal_alb" {
  type                     = "ingress"
  from_port                = 8101
  to_port                  = 8101
  protocol                 = "tcp"
  security_group_id        = aws_security_group.app.id
  source_security_group_id = aws_security_group.internal_alb.id
}

resource "aws_security_group" "data" {
  name   = "sahay-${var.environment}-data"
  vpc_id = module.vpc.vpc_id
}

resource "aws_security_group_rule" "data_postgres_from_app" {
  type                     = "ingress"
  from_port                = 5432
  to_port                  = 5432
  protocol                 = "tcp"
  security_group_id        = aws_security_group.data.id
  source_security_group_id = aws_security_group.app.id
}

resource "aws_security_group_rule" "data_redis_from_app" {
  type                     = "ingress"
  from_port                = 6379
  to_port                  = 6379
  protocol                 = "tcp"
  security_group_id        = aws_security_group.data.id
  source_security_group_id = aws_security_group.app.id
}

resource "aws_lb" "public" {
  name               = "sahay-${var.environment}-public"
  load_balancer_type = "application"
  subnets            = module.vpc.public_subnets
  security_groups    = [aws_security_group.alb.id]
  idle_timeout       = 120 # SSE streams
  access_logs {
    bucket  = aws_s3_bucket.alb_logs.id
    enabled = true
  }
}

resource "aws_s3_bucket" "alb_logs" { bucket_prefix = "sahay-${var.environment}-alb-logs-" }
resource "aws_s3_bucket_public_access_block" "alb_logs" {
  bucket                  = aws_s3_bucket.alb_logs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_server_side_encryption_configuration" "alb_logs" {
  bucket = aws_s3_bucket.alb_logs.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}

resource "aws_lb" "internal" {
  name               = "sahay-${var.environment}-mcp"
  internal           = true
  load_balancer_type = "application"
  subnets            = module.vpc.private_subnets
  security_groups    = [aws_security_group.internal_alb.id]
}

# The public listener only accepts HTTPS application traffic.  HTTP exists
# solely to redirect users to TLS, so cookies and PHI are never sent to the API
# over a clear-text application connection.
resource "aws_lb_target_group" "api" {
  name        = "sahay-${var.environment}-api"
  port        = 8000
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = module.vpc.vpc_id

  health_check {
    enabled             = true
    path                = "/readyz"
    protocol            = "HTTP"
    matcher             = "200"
    healthy_threshold   = 2
    unhealthy_threshold = 3
    timeout             = 5
    interval            = 15
  }
}

resource "aws_lb_target_group" "mcp" {
  for_each    = toset(var.mcp_servers)
  name        = "sahay-${var.environment}-mcp-${replace(each.key, "_", "-")}"
  port        = 8101
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = module.vpc.vpc_id

  health_check {
    enabled             = true
    path                = "/healthz"
    protocol            = "HTTP"
    matcher             = "200-399"
    healthy_threshold   = 2
    unhealthy_threshold = 3
    timeout             = 5
    interval            = 15
  }
}

resource "aws_lb_listener" "public_http" {
  load_balancer_arn = aws_lb.public.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type = "redirect"
    redirect {
      port        = "443"
      protocol    = "HTTPS"
      status_code = "HTTP_301"
    }
  }
}

resource "aws_lb_listener" "public_https" {
  load_balancer_arn = aws_lb.public.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.public_acm_certificate_arn

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.api.arn
  }
}

resource "aws_lb_listener" "internal_http" {
  count             = var.internal_acm_certificate_arn == null ? 1 : 0
  load_balancer_arn = aws_lb.internal.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      message_body = "Unknown MCP service"
      status_code  = "404"
    }
  }
}

resource "aws_lb_listener" "internal_https" {
  count             = var.internal_acm_certificate_arn == null ? 0 : 1
  load_balancer_arn = aws_lb.internal.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.internal_acm_certificate_arn
  default_action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      message_body = "Unknown MCP service"
      status_code  = "404"
    }
  }
}

resource "aws_lb_listener_rule" "mcp" {
  for_each     = toset(var.mcp_servers)
  listener_arn = var.internal_acm_certificate_arn == null ? aws_lb_listener.internal_http[0].arn : aws_lb_listener.internal_https[0].arn
  priority     = 100 + index(var.mcp_servers, each.key)

  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.mcp[each.key].arn
  }

  condition {
    http_header {
      http_header_name = "X-Sahay-Service"
      values           = [each.key]
    }
  }
}

# Baseline managed protections for the internet-facing ALB.  Application
# rate-limits still protect authenticated API routes; this ACL absorbs common
# exploit traffic before it reaches Fargate.
resource "aws_wafv2_web_acl" "public" {
  name  = "sahay-${var.environment}-public"
  scope = "REGIONAL"

  default_action {
    allow {}
  }

  rule {
    name     = "AWSManagedCommonRuleSet"
    priority = 1
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesCommonRuleSet"
        vendor_name = "AWS"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "SahayCommonRules"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "AWSManagedKnownBadInputs"
    priority = 2
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesKnownBadInputsRuleSet"
        vendor_name = "AWS"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "SahayKnownBadInputs"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "PerIpRateLimit"
    priority = 3
    action {
      block {}
    }
    statement {
      rate_based_statement {
        aggregate_key_type = "IP"
        limit              = 2000
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "SahayPerIpRateLimit"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "SahayPublicWaf"
    sampled_requests_enabled   = true
  }
}

resource "aws_wafv2_web_acl_association" "public" {
  resource_arn = aws_lb.public.arn
  web_acl_arn  = aws_wafv2_web_acl.public.arn
}

resource "aws_route53_record" "public" {
  count   = var.public_domain_name == null ? 0 : 1
  zone_id = var.route53_zone_id
  name    = var.public_domain_name
  type    = "A"

  alias {
    name                   = aws_lb.public.dns_name
    zone_id                = aws_lb.public.zone_id
    evaluate_target_health = true
  }
}

resource "aws_ecs_task_definition" "api" {
  family                   = "sahay-${var.environment}-api"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 1024
  memory                   = 2048
  execution_role_arn       = aws_iam_role.ecs_exec.arn
  task_role_arn            = aws_iam_role.ecs_task.arn
  container_definitions = jsonencode([{
    name                   = "api"
    image                  = var.api_image
    stopTimeout            = 60
    linuxParameters        = { initProcessEnabled = true, tmpfs = [{ containerPath = "/tmp", size = 64, mountOptions = ["noexec", "nosuid"] }] }
    readonlyRootFilesystem = true
    portMappings           = [{ containerPort = 8000 }]
    environment = concat(
      [{ name = "SAHAY_ENV", value = "prod" },
        {
          name  = "WEB_CONCURRENCY"
          value = "1"
        },
        { name = "SAHAY_DEV_LOGIN", value = "false" },
        { name = "SAHAY_LLM_PROVIDER", value = var.llm_provider },
        { name = "SAHAY_OIDC_ISSUER", value = var.oidc_issuer },
        { name = "SAHAY_OIDC_AUDIENCE", value = var.oidc_audience },
        { name = "SAHAY_CORS_ORIGINS", value = var.web_origin },
        # The API's direct peer is the public ALB; only its subnets may set X-Forwarded-For.
        { name = "SAHAY_TRUSTED_PROXY_CIDRS", value = join(",", module.vpc.public_subnets_cidr_blocks) },
      { name = "SAHAY_REDIS_URL", value = "rediss://${aws_elasticache_replication_group.redis.primary_endpoint_address}:6379" }],
      [for s in var.mcp_servers : { name = "SAHAY_MCP_${upper(s)}_URL", value = "${var.internal_acm_certificate_arn == null ? "http" : "https"}://${aws_lb.internal.dns_name}${var.internal_acm_certificate_arn == null ? ":80" : ""}/mcp" }]
    )
    secrets = concat([
      { name = "ANTHROPIC_API_KEY", valueFrom = aws_secretsmanager_secret.anthropic.arn },
      { name = "SAHAY_AUTH_SECRET", valueFrom = aws_secretsmanager_secret.auth.arn },
      { name = "SAHAY_DATABASE_URL", valueFrom = aws_secretsmanager_secret.database_url.arn },
      { name = "SAHAY_WHATSAPP_ACCESS_TOKEN", valueFrom = aws_secretsmanager_secret.whatsapp_access_token.arn },
      { name = "SAHAY_WHATSAPP_APP_SECRET", valueFrom = aws_secretsmanager_secret.whatsapp_app_secret.arn },
      { name = "SAHAY_WHATSAPP_VERIFY_TOKEN", valueFrom = aws_secretsmanager_secret.whatsapp_verify_token.arn },
      { name = "SAHAY_WHATSAPP_PHONE_NUMBER_ID", valueFrom = aws_secretsmanager_secret.whatsapp_phone_number_id.arn },
      { name = "SAHAY_OUTBOX_ENCRYPTION_KEY", valueFrom = aws_secretsmanager_secret.outbox_encryption_key.arn },
      ], [for name, secret in aws_secretsmanager_secret.mcp_token : {
        name      = "SAHAY_MCP_${upper(name)}_TOKEN"
        valueFrom = secret.arn
    }])
    logConfiguration = { logDriver = "awslogs", options = { awslogs-group = aws_cloudwatch_log_group.app.name, awslogs-region = var.region, awslogs-stream-prefix = "api" } }
    healthCheck      = { command = ["CMD-SHELL", "python -c \"import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/healthz')\""], interval = 15, retries = 3 }
  }])
}

resource "aws_ecs_service" "api" {
  name            = "sahay-${var.environment}-api"
  cluster         = aws_ecs_cluster.this.id
  task_definition = aws_ecs_task_definition.api.arn
  desired_count   = var.api_min_tasks
  lifecycle {
    ignore_changes = [desired_count]
  }
  launch_type                        = "FARGATE"
  health_check_grace_period_seconds  = 60
  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200
  load_balancer {
    target_group_arn = aws_lb_target_group.api.arn
    container_name   = "api"
    container_port   = 8000
  }
  network_configuration {
    subnets         = module.vpc.private_subnets
    security_groups = [aws_security_group.app.id]
  }
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
}

# The backend ships this exact entrypoint. It polls the Postgres inbound and
# outbound queues with leases/retries; it is intentionally a separate ECS
# service so API deployments do not terminate an in-flight delivery loop. The
# `sahay.channels.migrate_outbox` migration must run before this service starts.
resource "aws_ecs_task_definition" "whatsapp_worker" {
  family                   = "sahay-${var.environment}-whatsapp-worker"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.ecs_worker_exec.arn
  task_role_arn            = aws_iam_role.ecs_worker_task.arn

  container_definitions = jsonencode([{
    name                   = "whatsapp-worker"
    image                  = var.api_image
    stopTimeout            = 60
    linuxParameters        = { initProcessEnabled = true, tmpfs = [{ containerPath = "/tmp", size = 64, mountOptions = ["noexec", "nosuid"] }] }
    readonlyRootFilesystem = true
    command                = ["python", "-m", "sahay.channels.run_worker"]
    environment = [
      { name = "SAHAY_ENV", value = "prod" },
      { name = "SAHAY_REDIS_URL", value = "rediss://${aws_elasticache_replication_group.redis.primary_endpoint_address}:6379" },
    ]
    secrets = [
      { name = "SAHAY_DATABASE_URL", valueFrom = aws_secretsmanager_secret.database_url.arn },
      { name = "SAHAY_AUTH_SECRET", valueFrom = aws_secretsmanager_secret.auth.arn },
      { name = "SAHAY_WHATSAPP_ACCESS_TOKEN", valueFrom = aws_secretsmanager_secret.whatsapp_access_token.arn },
      { name = "SAHAY_WHATSAPP_PHONE_NUMBER_ID", valueFrom = aws_secretsmanager_secret.whatsapp_phone_number_id.arn },
      { name = "SAHAY_OUTBOX_ENCRYPTION_KEY", valueFrom = aws_secretsmanager_secret.outbox_encryption_key.arn },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.app.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "whatsapp-worker"
      }
    }
  }])
}

resource "aws_ecs_service" "whatsapp_worker" {
  name            = "sahay-${var.environment}-whatsapp-worker"
  cluster         = aws_ecs_cluster.this.id
  task_definition = aws_ecs_task_definition.whatsapp_worker.arn
  desired_count   = var.whatsapp_worker_tasks
  launch_type     = "FARGATE"

  network_configuration {
    subnets         = module.vpc.private_subnets
    security_groups = [aws_security_group.app.id]
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
}

# This is a one-shot task definition, not a service: a release runner invokes
# it and waits for exit 0 before changing API/worker task definitions.
resource "aws_ecs_task_definition" "outbox_migrate" {
  family                   = "sahay-${var.environment}-outbox-migrate"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.ecs_worker_exec.arn
  task_role_arn            = aws_iam_role.ecs_worker_task.arn

  container_definitions = jsonencode([{
    name    = "outbox-migrate"
    image   = var.api_image
    command = ["python", "-m", "sahay.channels.migrate_outbox"]
    secrets = [
      { name = "SAHAY_DATABASE_URL", valueFrom = aws_secretsmanager_secret.database_url.arn },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.app.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "outbox-migrate"
      }
    }
  }])
}

resource "aws_cloudwatch_metric_alarm" "whatsapp_worker_running" {
  alarm_name          = "sahay-${var.environment}-whatsapp-worker-not-running"
  alarm_description   = "The dedicated WhatsApp worker has no running tasks."
  namespace           = "ECS/ContainerInsights"
  metric_name         = "RunningTaskCount"
  statistic           = "Minimum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  dimensions = {
    ClusterName = aws_ecs_cluster.this.name
    ServiceName = aws_ecs_service.whatsapp_worker.name
  }
  alarm_actions = var.alert_sns_topic_arn == null ? [] : [var.alert_sns_topic_arn]
}

resource "aws_ecs_task_definition" "mcp" {
  for_each                 = toset(var.mcp_servers)
  family                   = "sahay-${var.environment}-mcp-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.mcp_exec[each.key].arn
  task_role_arn            = aws_iam_role.mcp_task[each.key].arn
  container_definitions = jsonencode([{
    name                   = each.key
    image                  = var.mcp_image
    stopTimeout            = 60
    linuxParameters        = { initProcessEnabled = true, tmpfs = [{ containerPath = "/tmp", size = 64, mountOptions = ["noexec", "nosuid"] }] }
    readonlyRootFilesystem = true
    command                = ["python", "-m", "sahay.mcp_servers.servers", each.key, "--http", "8101", "--host", "0.0.0.0"]
    portMappings           = [{ containerPort = 8101 }]
    environment            = [{ name = "SAHAY_ENV", value = "prod" }]
    # without the token the server refuses to bind 0.0.0.0: user_id is caller-supplied
    secrets = [
      { name = "SAHAY_MCP_TOKEN", valueFrom = aws_secretsmanager_secret.mcp_token[each.key].arn },
      { name = "SAHAY_DATABASE_URL", valueFrom = aws_secretsmanager_secret.database_url.arn },
    ]
    logConfiguration = { logDriver = "awslogs", options = { awslogs-group = aws_cloudwatch_log_group.app.name, awslogs-region = var.region, awslogs-stream-prefix = "mcp-${each.key}" } }
  }])
}

resource "aws_ecs_service" "mcp" {
  for_each                          = toset(var.mcp_servers)
  name                              = "sahay-${var.environment}-mcp-${each.key}"
  cluster                           = aws_ecs_cluster.this.id
  task_definition                   = aws_ecs_task_definition.mcp[each.key].arn
  desired_count                     = 2
  launch_type                       = "FARGATE"
  health_check_grace_period_seconds = 60
  load_balancer {
    target_group_arn = aws_lb_target_group.mcp[each.key].arn
    container_name   = each.key
    container_port   = 8101
  }
  network_configuration {
    subnets         = module.vpc.private_subnets
    security_groups = [aws_security_group.app.id]
  }
}

# Use the ECS CPU metric until the in-flight metric is emitted reliably.
resource "aws_appautoscaling_target" "api" {
  service_namespace  = "ecs"
  resource_id        = "service/${aws_ecs_cluster.this.name}/${aws_ecs_service.api.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  min_capacity       = var.api_min_tasks
  max_capacity       = var.api_max_tasks
}

resource "aws_appautoscaling_policy" "api_inflight" {
  name               = "sahay-${var.environment}-api-inflight"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = aws_appautoscaling_target.api.service_namespace
  resource_id        = aws_appautoscaling_target.api.resource_id
  scalable_dimension = aws_appautoscaling_target.api.scalable_dimension
  target_tracking_scaling_policy_configuration {
    target_value       = 80
    scale_in_cooldown  = 300
    scale_out_cooldown = 60
    predefined_metric_specification {
      predefined_metric_type = "ECSServiceAverageCPUUtilization"
    }
  }
}
