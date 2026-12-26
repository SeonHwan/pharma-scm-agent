locals {
  ssm_arn_prefix = "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/pharma"
}

resource "aws_ecs_task_definition" "app" {
  family = "pharma-scm-agent"

  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 1024
  memory                   = 3072

  execution_role_arn = aws_iam_role.execution.arn

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }

  container_definitions = jsonencode([
    {
      name      = "api"
      image     = "${aws_ecr_repository.app.repository_url}:${var.app_image_tag}"
      essential = true

      portMappings = [{ containerPort = 8000, protocol = "tcp" }]

      secrets = [
        { name = "PHARMA_API_KEY", valueFrom = "${local.ssm_arn_prefix}/api_key" },
        { name = "ANTHROPIC_API_KEY", valueFrom = "${local.ssm_arn_prefix}/anthropic_api_key" },
        { name = "PHARMA_RO_DSN", valueFrom = "${local.ssm_arn_prefix}/ro_dsn" },
        { name = "PHARMA_EXT_DSN", valueFrom = "${local.ssm_arn_prefix}/ext_dsn" },
      ]

      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.api.name
          "awslogs-region"        = var.region
          "awslogs-stream-prefix" = "api"
        }
      }
    }
  ])
}

resource "aws_ecs_task_definition" "restore" {
  family = "pharma-restore"

  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 1024

  execution_role_arn = aws_iam_role.execution.arn

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }

  container_definitions = jsonencode([
    {
      name      = "restore"
      image     = "${aws_ecr_repository.app.repository_url}:${var.restore_image_tag}"
      essential = true

      environment = [
        { name = "PGHOST", value = aws_db_instance.main.address },
        { name = "PGUSER", value = aws_db_instance.main.username },
        { name = "PGDATABASE", value = aws_db_instance.main.db_name },
      ]

      secrets = [
        { name = "PGPASSWORD", valueFrom = "${local.ssm_arn_prefix}/db_admin_password" },
        { name = "DB_RO_PASSWORD", valueFrom = "${local.ssm_arn_prefix}/db_ro_password" },
        { name = "DB_EXT_PASSWORD", valueFrom = "${local.ssm_arn_prefix}/db_ext_password" },
      ]

      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.api.name
          "awslogs-region"        = var.region
          "awslogs-stream-prefix" = "restore"
        }
      }
    }
  ])
}
