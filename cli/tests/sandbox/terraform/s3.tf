data "aws_caller_identity" "current" {}

# T24 (private case): bucket-level Block Public Access off, no policy, no public ACL.
resource "aws_s3_bucket" "bpa_off" {
  bucket        = "${var.name_prefix}-${data.aws_caller_identity.current.account_id}-bpa-off"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "bpa_off" {
  bucket                  = aws_s3_bucket.bpa_off.id
  block_public_acls       = false
  ignore_public_acls      = false
  block_public_policy     = false
  restrict_public_buckets = false
}

# T24 (public case), opt-in only. Empty bucket; the policy only allows reading objects under
# public/. The account-level Block Public Access is never changed here.
resource "aws_s3_bucket" "public" {
  count         = var.enable_public_bucket_test ? 1 : 0
  bucket        = "${var.name_prefix}-${data.aws_caller_identity.current.account_id}-public"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "public" {
  count                   = var.enable_public_bucket_test ? 1 : 0
  bucket                  = aws_s3_bucket.public[0].id
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = false
  restrict_public_buckets = false
}

resource "aws_s3_bucket_policy" "public" {
  count  = var.enable_public_bucket_test ? 1 : 0
  bucket = aws_s3_bucket.public[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "InfravizSandboxPublicRead"
      Effect    = "Allow"
      Principal = "*"
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.public[0].arn}/public/*"
    }]
  })
  depends_on = [aws_s3_bucket_public_access_block.public]
}
