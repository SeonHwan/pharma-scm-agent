variable "region" {
  type    = string
  default = "ap-northeast-2"
}

variable "azs" {
  type    = list(string)
  default = ["ap-northeast-2c", "ap-northeast-2d"]
}

variable "kubernetes_version" {
  type    = string
  default = "1.37"
}

variable "allowed_cidrs" {
  type        = list(string)
  description = "클러스터 API 접속을 허용할 IP 목록. 예: [\"1.2.3.4/32\"]"

  validation {
    condition     = length(var.allowed_cidrs) > 0 && alltrue([for c in var.allowed_cidrs : can(cidrhost(c, 0)) && c != "0.0.0.0/0"])
    error_message = "비어 있지 않아야 하고, 모두 올바른 CIDR이어야 하며, 전 세계 개방(0.0.0.0/0)은 허용하지 않는다."
  }
}

variable "node_instance_type" {
  type    = string
  default = "t4g.large"
}

variable "node_count" {
  type    = number
  default = 2
}

variable "db_password" {
  type      = string
  sensitive = true
}
