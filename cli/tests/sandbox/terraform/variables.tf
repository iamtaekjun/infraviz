variable "region" {
  description = "Region for every sandbox resource."
  type        = string
  default     = "ap-northeast-2"
}

variable "profile" {
  description = "AWS CLI profile with permission to create the sandbox (an admin of a sandbox account)."
  type        = string
  default     = null
}

variable "name_prefix" {
  description = "Prefix for names and tags."
  type        = string
  default     = "infraviz-sbx"
}

variable "instance_type" {
  type    = string
  default = "t3.micro"
}

# Hourly-billed parts can be switched off. Scenarios that need them are skipped by the tests.
variable "enable_nat" {
  description = "NAT gateway (hourly + data). Needed for the IPv4 -> NAT classification (T02)."
  type        = bool
  default     = true
}

variable "enable_alb" {
  description = "Application Load Balancer and target groups (hourly + LCU). Scenarios T08, T09."
  type        = bool
  default     = true
}

variable "enable_rds" {
  description = "Smallest PostgreSQL instance (hourly, about 10 minutes to create). Scenario T13."
  type        = bool
  default     = true
}

variable "enable_public_bucket_test" {
  description = <<-EOT
    Creates an empty bucket with a public read policy (T24 public case). Off by default.
    Fails on purpose when the account-level Block Public Access blocks public policies;
    this configuration never changes account-level settings.
  EOT
  type        = bool
  default     = false
}
