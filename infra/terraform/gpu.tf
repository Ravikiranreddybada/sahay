# Optional L4 inference lane. This capacity is separate from the Fargate API.
data "aws_ssm_parameter" "ecs_gpu_ami" {
  name = "/aws/service/ecs/optimized-ami/amazon-linux-2023/gpu/recommended/image_id"
}

resource "aws_security_group" "gpu_inference" {
  name   = "sahay-${var.environment}-gpu-inference"
  vpc_id = module.vpc.vpc_id
  ingress {
    from_port       = 8000
    to_port         = 8000
    protocol        = "tcp"
    security_groups = [aws_security_group.internal_alb.id]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_iam_role" "gpu_ecs_instance" {
  name = "sahay-${var.environment}-gpu-ecs-instance"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ec2.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "gpu_ecs_instance" {
  role       = aws_iam_role.gpu_ecs_instance.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEC2ContainerServiceforEC2Role"
}

resource "aws_iam_instance_profile" "gpu_ecs_instance" {
  name = "sahay-${var.environment}-gpu-ecs-instance"
  role = aws_iam_role.gpu_ecs_instance.name
}

resource "aws_launch_template" "gpu_inference" {
  name_prefix   = "sahay-${var.environment}-gpu-"
  image_id      = data.aws_ssm_parameter.ecs_gpu_ami.value
  instance_type = "g6.xlarge"
  iam_instance_profile { arn = aws_iam_instance_profile.gpu_ecs_instance.arn }
  vpc_security_group_ids = [aws_security_group.gpu_inference.id]
  user_data = base64encode(<<-EOT
    #!/bin/bash
    echo ECS_CLUSTER=${aws_ecs_cluster.this.name} >> /etc/ecs/ecs.config
    echo ECS_ENABLE_GPU_SUPPORT=true >> /etc/ecs/ecs.config
  EOT
  )
  block_device_mappings {
    device_name = "/dev/xvda"
    ebs {
      volume_size = 100
      encrypted   = true
      kms_key_id  = aws_kms_key.data.arn
    }
  }
}

resource "aws_autoscaling_group" "gpu_inference" {
  name                = "sahay-${var.environment}-gpu-inference"
  min_size            = 0
  max_size            = 4
  desired_capacity    = 0
  vpc_zone_identifier = module.vpc.private_subnets
  launch_template {
    id      = aws_launch_template.gpu_inference.id
    version = "$Latest"
  }
  tag {
    key                 = "AmazonECSManaged"
    value               = true
    propagate_at_launch = true
  }
}

resource "aws_ecs_capacity_provider" "gpu_inference" {
  name = "sahay-${var.environment}-gpu-inference"
  auto_scaling_group_provider {
    auto_scaling_group_arn = aws_autoscaling_group.gpu_inference.arn
    managed_scaling {
      status                    = "ENABLED"
      target_capacity           = 80
      minimum_scaling_step_size = 1
      maximum_scaling_step_size = 2
    }
    managed_termination_protection = "DISABLED"
  }
}

resource "aws_ecs_cluster_capacity_providers" "gpu_inference" {
  cluster_name       = aws_ecs_cluster.this.name
  capacity_providers = ["FARGATE", "FARGATE_SPOT", aws_ecs_capacity_provider.gpu_inference.name]
  default_capacity_provider_strategy {
    capacity_provider = "FARGATE"
    weight            = 1
  }
}

resource "aws_ecs_task_definition" "gpu_inference" {
  family                   = "sahay-${var.environment}-gpu-inference"
  requires_compatibilities = ["EC2"]
  network_mode             = "awsvpc"
  cpu                      = 4096
  memory                   = 14336
  execution_role_arn       = aws_iam_role.ecs_exec.arn
  task_role_arn            = aws_iam_role.ecs_task.arn
  container_definitions = jsonencode([{
    name                 = "vllm"
    image                = var.local_llm_image
    essential            = true
    portMappings         = [{ containerPort = 8000 }]
    resourceRequirements = [{ type = "GPU", value = "1" }]
    command              = ["--model", var.local_llm_model]
    healthCheck = {
      command     = ["CMD-SHELL", "python -c \"import json,urllib.request; req=urllib.request.Request('http://127.0.0.1:8000/v1/completions',data=json.dumps({'model':'${var.local_llm_model}','prompt':'health','max_tokens':1}).encode(),headers={'Content-Type':'application/json'}); urllib.request.urlopen(req,timeout=20)\""]
      interval    = 60
      timeout     = 30
      retries     = 3
      startPeriod = 300
    }
  }])
}

resource "aws_ecs_service" "gpu_inference" {
  name            = "sahay-${var.environment}-gpu-inference"
  cluster         = aws_ecs_cluster.this.id
  task_definition = aws_ecs_task_definition.gpu_inference.arn
  desired_count   = 0
  capacity_provider_strategy {
    capacity_provider = aws_ecs_capacity_provider.gpu_inference.name
    weight            = 1
  }
  network_configuration {
    subnets         = module.vpc.private_subnets
    security_groups = [aws_security_group.gpu_inference.id]
  }
}
