"""World behind examples/sample-snapshot.json: 2 AZs, ALB -> 2 EC2, RDS, Lambda, S3."""

from __future__ import annotations

from worlds import B, ingress, route


def build() -> B:
    b = B().vpc("vpc-0a1", "10.20.0.0/16", name="prod-vpc")
    for sid, az, cidr, name, public in (
        ("subnet-puba", "a", "10.20.0.0/24", "public-a", True),
        ("subnet-pubc", "c", "10.20.1.0/24", "public-c", True),
        ("subnet-pria", "a", "10.20.10.0/24", "private-a", False),
        ("subnet-pric", "c", "10.20.11.0/24", "private-c", False),
    ):
        b.subnet(sid, "vpc-0a1", az, cidr, name=name, public_ip=public)
    b.igw("igw-01", "vpc-0a1", name="prod-igw")
    b.nat("nat-01", "subnet-puba", private_ip="10.20.0.15", name="prod-nat-a")
    b.rt(
        "rtb-pub",
        [route("0.0.0.0/0", GatewayId="igw-01")],
        ["subnet-puba", "subnet-pubc"],
        vpc="vpc-0a1",
        name="public-rt",
    )
    b.rt(
        "rtb-main",
        [route("0.0.0.0/0", NatGatewayId="nat-01")],
        vpc="vpc-0a1",
        main=True,
        name="private-rt",
    )
    b.nacl(
        "acl-default",
        ["subnet-puba", "subnet-pubc", "subnet-pria", "subnet-pric"],
        vpc="vpc-0a1",
        default=True,
    )
    b.sg("sg-alb", [ingress("tcp", 443, 443, "0.0.0.0/0")], vpc="vpc-0a1", name="alb-sg")
    b.sg("sg-web", [ingress("tcp", 8080, 8080, "sg-alb")], vpc="vpc-0a1", name="web-sg")
    b.sg("sg-db", [ingress("tcp", 5432, 5432, "sg-web")], vpc="vpc-0a1", name="db-sg")
    b.instance("i-web1", [("eni-web1", "subnet-pria", "10.20.10.21", ["sg-web"])], name="web1")
    b.instance("i-web2", [("eni-web2", "subnet-pric", "10.20.11.22", ["sg-web"])], name="web2")
    tg = b.tg(
        "web-tg",
        port=8080,
        vpc="vpc-0a1",
        targets=[
            {"Id": "i-web1", "Port": 8080, "AvailabilityZone": "ap-northeast-2a"},
            {"Id": "i-web2", "Port": 8080, "AvailabilityZone": "ap-northeast-2c"},
        ],
    )
    alb = b.lb("web-alb", ["subnet-puba", "subnet-pubc"], ["sg-alb"], vpc="vpc-0a1")
    b.listener(alb, 443, "HTTPS", tg)
    b.rds(
        "app-db",
        "a",
        ["subnet-pria", "subnet-pric"],
        ["sg-db"],
        multi_az=True,
        secondary="c",
        vpc="vpc-0a1",
    )
    b.lambda_fn("thumbnailer", env={"SIZE": "256", "QUALITY": "80"})
    b.bucket("example-assets", pab=None, public_policy=False)
    return b
