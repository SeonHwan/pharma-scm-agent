resource "aws_db_subnet_group" "main" {
  name        = "pharma-db-subnets"
  description = "pharma-db subnets"
  subnet_ids  = data.aws_subnets.selected.ids
}

data "aws_ssm_parameter" "db_admin_password" {
  name = "/pharma/db_admin_password"
}

resource "aws_db_instance" "main" {
  identifier = "pharma-db"

  engine         = "postgres"
  engine_version = "17"
  instance_class = "db.t4g.micro"

  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true

  db_name  = "pharma"
  username = "pharma_admin"
  password = data.aws_ssm_parameter.db_admin_password.value

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  publicly_accessible    = false
  multi_az               = false

  backup_retention_period      = 1
  performance_insights_enabled = false

  deletion_protection      = false
  skip_final_snapshot      = true
  delete_automated_backups = true
}
