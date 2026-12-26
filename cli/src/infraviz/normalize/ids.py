"""Node ID construction. The only place that knows ID formats (SPEC §4.2, §4.6)."""

from __future__ import annotations

EC2_KINDS = {
    "vpc": "vpc",
    "subnet": "subnet",
    "internet_gateway": "internet-gateway",
    "egress_only_internet_gateway": "egress-only-internet-gateway",
    "nat_gateway": "natgateway",
    "vpc_endpoint": "vpc-endpoint",
    "route_table": "route-table",
    "network_acl": "network-acl",
    "security_group": "security-group",
    "eni": "network-interface",
    "ec2_instance": "instance",
}


def ec2_arn(partition: str, region: str, account: str, node_type: str, short_id: str) -> str:
    return f"arn:{partition}:ec2:{region}:{account}:{EC2_KINDS[node_type]}/{short_id}"


def account_node(account: str) -> str:
    return f"synthetic:account:{account}"


def region_node(region: str) -> str:
    return f"synthetic:region:{region}"


def managed_network_node(region: str) -> str:
    return f"synthetic:aws_managed_network:{region}"


def az_node(region: str, az: str, vpc_id: str) -> str:
    return f"synthetic:az:{region}:{az}:{vpc_id}"


def external_node(vpc_id: str, target_id: str) -> str:
    # Scoped per VPC because external_target's parent is a VPC and one TGW/peering can be
    # referenced from several VPCs (docs/QUESTIONS.md Q-008).
    return f"external:{vpc_id}:{target_id}"


def s3_bucket(partition: str, name: str) -> str:
    return f"arn:{partition}:s3:::{name}"


def relationship(
    category: str, kind: str, source: str, target: str, discriminator: str | None = None
) -> str:
    base = f"rel:{category}:{kind}:{source}:{target}"
    return f"{base}:{discriminator}" if discriminator else base


def unresolved(subject: str, expected_kind: str, discriminator: str | None = None) -> str:
    base = f"unres:{subject}:{expected_kind}"
    return f"{base}:{discriminator}" if discriminator else base
