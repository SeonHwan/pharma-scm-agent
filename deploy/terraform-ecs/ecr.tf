resource "aws_ecr_repository" "app" {
  name = "pharma-scm-agent"

  image_tag_mutability = "IMMUTABLE"

  force_delete = true
}
