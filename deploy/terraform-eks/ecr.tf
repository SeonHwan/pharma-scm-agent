resource "aws_ecr_repository" "app" {
  name = "pharma-tfeks-app-ecr"

  image_tag_mutability = "IMMUTABLE"

  force_delete = true
}

resource "aws_ecr_repository" "restore" {
  name                 = "pharma-tfeks-restore-ecr"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true
}
