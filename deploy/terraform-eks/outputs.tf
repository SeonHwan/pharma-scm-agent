output "rds_endpoint" {
  value = aws_db_instance.main.address
}

output "app_repository_url" {
  value = aws_ecr_repository.app.repository_url
}

output "restore_repository_url" {
  value = aws_ecr_repository.restore.repository_url
}

output "cluster_name" {
  value = aws_eks_cluster.main.name
}
