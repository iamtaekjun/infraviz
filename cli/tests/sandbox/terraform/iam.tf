# The read-only role infraviz scans with. Its policy is the committed one generated from the
# allowlist, so a sandbox scan with no AccessDenied verifies the IAM action names (V-002).
resource "aws_iam_role" "infraviz" {
  name                 = "${var.name_prefix}-readonly"
  max_session_duration = 3600
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "infraviz" {
  name   = "infraviz-readonly"
  role   = aws_iam_role.infraviz.id
  policy = file("${path.module}/../../../../policy/infraviz-readonly-policy.json")
}
