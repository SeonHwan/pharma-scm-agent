resource "aws_security_group" "rds" {
  name        = "pharma-tfeks-rds-sg"
  description = "PostgreSQL from EKS cluster security group"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description     = "PostgreSQL from EKS"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_eks_cluster.main.vpc_config[0].cluster_security_group_id]
  }
}

resource "aws_db_subnet_group" "main" {
  name       = "pharma-tfeks-db-subnets"
  subnet_ids = data.aws_subnets.selected.ids
}

resource "aws_db_instance" "main" {
  identifier     = "pharma-tfeks-db"
  engine         = "postgres"
  engine_version = "17"
  instance_class = "db.t4g.micro"

  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true

  username = "pharma_admin"
  password = var.db_password

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  publicly_accessible    = false
  multi_az               = false

  monitoring_interval          = 0
  performance_insights_enabled = false
  backup_retention_period      = 0

  deletion_protection      = false
  skip_final_snapshot      = true
  delete_automated_backups = true
  apply_immediately        = true
}
