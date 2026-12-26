data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

# T01: instance in a private subnet with a secondary ENI in another subnet and another SG.
resource "aws_instance" "web" {
  ami                    = data.aws_ssm_parameter.al2023.value
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.private[0].id
  vpc_security_group_ids = [aws_security_group.web.id]
  ipv6_address_count     = 1
  metadata_options {
    http_tokens = "required"
  }
  tags = { Name = "${var.name_prefix}-web", Env = "sandbox" }
}

resource "aws_network_interface" "secondary" {
  subnet_id       = aws_subnet.mixed.id
  security_groups = [aws_security_group.secondary.id]
  tags            = { Name = "${var.name_prefix}-secondary" }
}

resource "aws_network_interface_attachment" "secondary" {
  instance_id          = aws_instance.web.id
  network_interface_id = aws_network_interface.secondary.id
  device_index         = 1
}
