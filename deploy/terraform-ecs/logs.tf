resource "aws_cloudwatch_log_group" "api" {
  name = "/ecs/pharma-scm-agent"

  retention_in_days = 7
}
