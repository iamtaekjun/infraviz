# T08: internet-facing ALB in three AZs. T09: IP target group with one in-VPC target
# and one outside-VPC target (AvailabilityZone "all"); listener rule picks it by path.
resource "aws_lb" "this" {
  count              = var.enable_alb ? 1 : 0
  name               = "${var.name_prefix}-alb"
  load_balancer_type = "application"
  internal           = false
  subnets            = aws_subnet.public[*].id
  security_groups    = [aws_security_group.alb.id]
}

resource "aws_lb_target_group" "instance" {
  count       = var.enable_alb ? 1 : 0
  name        = "${var.name_prefix}-inst"
  port        = 8080
  protocol    = "HTTP"
  target_type = "instance"
  vpc_id      = aws_vpc.this.id
}

resource "aws_lb_target_group_attachment" "instance" {
  count            = var.enable_alb ? 1 : 0
  target_group_arn = aws_lb_target_group.instance[0].arn
  target_id        = aws_instance.web.id
  port             = 8080
}

resource "aws_lb_target_group" "ip" {
  count       = var.enable_alb ? 1 : 0
  name        = "${var.name_prefix}-ip"
  port        = 9000
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = aws_vpc.this.id
}

resource "aws_lb_target_group_attachment" "ip_in_vpc" {
  count            = var.enable_alb ? 1 : 0
  target_group_arn = aws_lb_target_group.ip[0].arn
  target_id        = aws_network_interface.secondary.private_ip
  port             = 9000
}

resource "aws_lb_target_group_attachment" "ip_outside" {
  count             = var.enable_alb ? 1 : 0
  target_group_arn  = aws_lb_target_group.ip[0].arn
  target_id         = "10.99.0.10"
  availability_zone = "all"
  port              = 9000
}

resource "aws_lb_listener" "http" {
  count             = var.enable_alb ? 1 : 0
  load_balancer_arn = aws_lb.this[0].arn
  port              = 80
  protocol          = "HTTP"
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.instance[0].arn
  }
}

resource "aws_lb_listener_rule" "ip_path" {
  count        = var.enable_alb ? 1 : 0
  listener_arn = aws_lb_listener.http[0].arn
  priority     = 10
  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.ip[0].arn
  }
  condition {
    path_pattern {
      values = ["/ip/*"]
    }
  }
}
