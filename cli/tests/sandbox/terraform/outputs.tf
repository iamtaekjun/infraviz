output "region" {
  value = var.region
}

output "scan_role_arn" {
  description = "Put this in ~/.aws/config as role_arn of the profile infraviz scans with."
  value       = aws_iam_role.infraviz.arn
}

# Expected facts for tests/sandbox/test_sandbox.py (`terraform output -json > outputs.json`).
output "expected" {
  value = {
    vpc_id              = aws_vpc.this.id
    public_subnet_ids   = aws_subnet.public[*].id
    private_subnet_ids  = aws_subnet.private[*].id
    mixed_subnet_id     = aws_subnet.mixed.id
    instance_id         = aws_instance.web.id
    secondary_eni_id    = aws_network_interface.secondary.id
    web_sg_id           = aws_security_group.web.id
    secondary_sg_id     = aws_security_group.secondary.id
    nat_enabled         = var.enable_nat
    alb_arn             = var.enable_alb ? aws_lb.this[0].arn : null
    ip_target_group_arn = var.enable_alb ? aws_lb_target_group.ip[0].arn : null
    rds_arn             = var.enable_rds ? aws_db_instance.this[0].arn : null
    bpa_off_bucket      = aws_s3_bucket.bpa_off.bucket
    public_bucket       = var.enable_public_bucket_test ? aws_s3_bucket.public[0].bucket : null
  }
}
