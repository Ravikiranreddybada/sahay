# The account IAM policies and service grants control access to this key.
resource "aws_kms_key" "data" {
  description             = "Sahay ${var.environment} data encryption"
  enable_key_rotation     = true
  deletion_window_in_days = 30
  lifecycle { prevent_destroy = true }
}

resource "aws_kms_alias" "data" {
  name          = "alias/sahay-${var.environment}-data"
  target_key_id = aws_kms_key.data.key_id
}
