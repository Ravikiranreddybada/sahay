variable "environment" {
  type        = string
  description = "Short environment identifier used to isolate deployed resource names."
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{0,6}[a-z0-9]$", var.environment))
    error_message = "environment must be 2 to 8 lowercase letters, digits, or hyphens, beginning with a letter."
  }
}

variable "region" {
  type    = string
  default = "ap-south-1"
}

variable "api_image" {
  type        = string
  description = "Immutable API image reference, preferably pinned by digest."
}

variable "mcp_image" {
  type        = string
  description = "Immutable MCP image reference, preferably pinned by digest."
}

variable "public_acm_certificate_arn" {
  type        = string
  description = "Issued ACM certificate ARN in this region for the public HTTPS listener."
}

variable "oidc_issuer" {
  type        = string
  description = "OIDC issuer URL used to validate production access tokens."
}

variable "oidc_audience" {
  type        = string
  description = "OIDC audience/client identifier for Sahay API access tokens."
}

variable "web_origin" {
  type        = string
  description = "Canonical HTTPS origin of the web application allowed by API CORS."
}

variable "public_domain_name" {
  type        = string
  default     = null
  nullable    = true
  description = "Optional DNS name to create an alias record for."
}

variable "route53_zone_id" {
  type        = string
  default     = null
  nullable    = true
  description = "Optional Route 53 hosted-zone ID for public_domain_name."

  validation {
    condition     = (var.public_domain_name == null) == (var.route53_zone_id == null)
    error_message = "Set public_domain_name and route53_zone_id together, or leave both unset."
  }
}

variable "api_min_tasks" {
  type    = number
  default = 6 # 2 per AZ (HA); Little's law sizing in capacity-estimation.md
}

variable "api_max_tasks" {
  type    = number
  default = 40
}

variable "whatsapp_worker_tasks" {
  type        = number
  default     = 2
  description = "Dedicated WhatsApp outbox worker count. Requires the Postgres outbox migration before deployment."

  validation {
    condition     = var.whatsapp_worker_tasks >= 1 && var.whatsapp_worker_tasks <= 10
    error_message = "Configure between one and ten WhatsApp worker tasks."
  }
}

variable "alert_sns_topic_arn" {
  type        = string
  default     = null
  nullable    = true
  description = "Optional SNS topic for production alarms. Alarms still record state when unset."
}

variable "paging_subscription_endpoint" {
  type        = string
  default     = null
  nullable    = true
  description = "Optional HTTPS or email endpoint subscribed to the managed paging SNS topic."
}

variable "internal_acm_certificate_arn" {
  type        = string
  default     = null
  nullable    = true
  description = "ACM certificate for TLS from API tasks to the internal MCP ALB. Required outside dev."
}

variable "mcp_token_rotation_lambda_arn" {
  type        = string
  default     = null
  nullable    = true
  description = "Optional approved rotation Lambda ARN for MCP service secrets. Leave unset until supplied."
}

variable "enable_second_region" {
  type        = bool
  default     = false
  description = "Reserved DR switch. False accepts single-region app downtime and creates no second-region resources."
}

variable "pgbouncer_enabled" {
  type        = bool
  default     = false
  description = "Use the RDS Proxy endpoint as the database connection pooler."
}

variable "llm_provider" {
  type        = string
  default     = "anthropic"
  description = "Explicit LLM provider for production workloads."

  validation {
    condition     = contains(["anthropic", "gemini", "offline"], var.llm_provider)
    error_message = "Choose an explicit supported LLM provider."
  }
}

variable "mcp_servers" {
  type    = list(string)
  default = ["orders", "care_services", "claims", "care_journeys", "health_records"]
}

variable "local_llm_image" {
  type        = string
  default     = "vllm/vllm-openai:v0.8.5"
  description = "Pinned vLLM OpenAI-compatible container image for the optional GPU lane."
}

variable "local_llm_model" {
  type        = string
  default     = "Qwen/Qwen3-8B"
  description = "Candidate model served by the optional L4 inference lane."
}
