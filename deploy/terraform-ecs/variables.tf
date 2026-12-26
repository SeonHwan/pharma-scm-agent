variable "region" {
  type    = string
  default = "ap-northeast-2"
}

variable "azs" {
  type        = list(string)
  default     = ["ap-northeast-2c", "ap-northeast-2d"]
  description = "ALB와 서비스가 함께 쓸 AZ"
}

variable "allowed_cidrs" {
  type        = list(string)
  description = "ALB 80을 허용할 IP 목록. 예: [\"1.2.3.4/32\"]"

  validation {
    condition     = length(var.allowed_cidrs) > 0 && alltrue([for c in var.allowed_cidrs : can(cidrhost(c, 0)) && c != "0.0.0.0/0"])
    error_message = "비어 있지 않아야 하고, 모두 올바른 CIDR이어야 하며, 전 세계 개방(0.0.0.0/0)은 허용하지 않는다."
  }
}

variable "app_image_tag" {
  type        = string
  default     = "ea13c2a"
  description = "앱 이미지 태그"
}

variable "restore_image_tag" {
  type        = string
  default     = "restore-ea13c2a"
  description = "DB 복원 이미지 태그"
}

variable "desired_count" {
  type        = number
  default     = 1
  description = "서비스가 유지할 앱 태스크 수"
}

variable "github_subject" {
  type        = string
  default     = "SeonHwan@60860713/pharma-scm-agent@1473726648"
  description = "배포 역할을 맡을 수 있는 GitHub 저장소의 sub 표기(불변 형식)"
}
