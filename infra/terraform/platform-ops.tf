resource "aws_secretsmanager_secret_rotation" "mcp_token" {
  for_each            = var.mcp_token_rotation_lambda_arn == null ? {} : aws_secretsmanager_secret.mcp_token
  secret_id           = each.value.id
  rotation_lambda_arn = var.mcp_token_rotation_lambda_arn
  rotation_rules { automatically_after_days = 30 }
}

resource "aws_sns_topic" "paging" {
  name              = "sahay-${var.environment}-paging"
  kms_master_key_id = aws_kms_key.data.id
}
resource "aws_sns_topic_subscription" "paging" {
  count     = var.paging_subscription_endpoint == null ? 0 : 1
  topic_arn = aws_sns_topic.paging.arn
  protocol  = startswith(var.paging_subscription_endpoint, "https://") ? "https" : "email"
  endpoint  = var.paging_subscription_endpoint
}

resource "aws_budgets_budget" "monthly" {
  name         = "sahay-${var.environment}-monthly"
  budget_type  = "COST"
  limit_amount = "500"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"
  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 80
    threshold_type            = "PERCENTAGE"
    notification_type         = "ACTUAL"
    subscriber_sns_topic_arns = [aws_sns_topic.paging.arn]
  }
}

resource "aws_cloudwatch_dashboard" "platform" {
  dashboard_name = "sahay-${var.environment}-platform"
  dashboard_body = jsonencode({ widgets = [{ type = "metric", width = 12, height = 6, properties = { metrics = [["AWS/ECS", "CPUUtilization", "ServiceName", aws_ecs_service.api.name, "ClusterName", aws_ecs_cluster.this.name]], period = 300, stat = "Average", region = var.region, title = "API CPU" } }, { type = "metric", width = 12, height = 6, properties = { metrics = [["AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", "LoadBalancer", aws_lb.public.arn_suffix]], period = 60, stat = "Sum", region = var.region, title = "API 5XX" } }] })
}

resource "aws_cloudwatch_metric_alarm" "api_5xx" {
  alarm_name          = "sahay-${var.environment}-api-5xx"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HTTPCode_Target_5XX_Count"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 5
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  dimensions          = { LoadBalancer = aws_lb.public.arn_suffix }
  alarm_actions       = [aws_sns_topic.paging.arn]
}
